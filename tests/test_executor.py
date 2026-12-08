"""E9, E12, E17, E25, E39, E40, E53, E54, E55: the executor and the execute node. Increment 4
adds E1, E45, E47, A1 and F1: a raise inside apply is an unknown effect, never a silent false.

The executor applies an approved remediation exactly once, through seven steps in a fixed order,
and writes the audit trail as it goes. These tests drive it through a recording source, so the
order of every read, check and write is visible, and read the audit file back line by line.
"""

import hashlib
import inspect
import json
import threading
from datetime import UTC, datetime, timedelta
from functools import partial
from pathlib import Path
from typing import Any

import pytest
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command

from agentops.actions import executor
from agentops.actions.audit import AuditLog
from agentops.actions.registry import Registry, default_registry, idempotency_key
from agentops.fakes import scripted_model_for
from agentops.graph import build_graph, checkpoint_serializer
from agentops.nodes.execute import after_execute
from agentops.nodes.execute import execute as execute_node
from agentops.nodes.router import route_to_sources
from agentops.nodes.verify import next_step_fields
from agentops.sources.base import (
    ActionRequest,
    ActionResult,
    AppliedAction,
    ConfigValue,
    DependencyStatus,
    Deployment,
    LogLine,
    Series,
    Window,
)
from agentops.sources.scenario import Scenario, load_scenario
from agentops.sources.simulator import SimulatorSource, ledger_path_for
from agentops.state import (
    Approval,
    ApprovalChoice,
    ExecutionRecord,
    Hypothesis,
    IncidentState,
    Remediation,
    new_incident,
)

SCENARIOS_DIR = Path(__file__).resolve().parents[1] / "scenarios"


class RecordingSource:
    """Wraps a real source and writes every call's name into a shared `calls` list."""

    def __init__(
        self, inner: SimulatorSource, calls: list[str], apply_error: Exception | None = None
    ) -> None:
        self.inner = inner
        self.calls = calls
        self.apply_error = apply_error

    def get_logs(self, service: str, window: Window, query: str | None) -> list[LogLine]:
        self.calls.append("get_logs")
        return self.inner.get_logs(service, window, query)

    def get_metrics(self, service: str, names: list[str], window: Window) -> list[Series]:
        self.calls.append("get_metrics")
        return self.inner.get_metrics(service, names, window)

    def get_deployments(self, service: str, window: Window) -> list[Deployment]:
        self.calls.append("get_deployments")
        return self.inner.get_deployments(service, window)

    def get_config(self, service: str) -> dict[str, ConfigValue]:
        self.calls.append("get_config")
        return self.inner.get_config(service)

    def get_dependency_health(self, service: str) -> list[DependencyStatus]:
        self.calls.append("get_dependency_health")
        return self.inner.get_dependency_health(service)

    def apply(self, action: ActionRequest, idempotency_key: str) -> ActionResult:
        self.calls.append("apply")
        if self.apply_error is not None:
            raise self.apply_error
        return self.inner.apply(action, idempotency_key)

    def ledger(self) -> list[AppliedAction]:
        self.calls.append("ledger")
        return self.inner.ledger()


class RecordingRegistry(Registry):
    """The default registry, writing `registry` on lookup and `params` on validation."""

    def __init__(self, calls: list[str]) -> None:
        self._entries = {name: default_registry().get(name) for name in default_registry().names()}
        self.calls = calls
        self.validating = False

    def get(self, name: str) -> Any:
        # validate_params looks the entry up itself; only the executor's own lookup counts.
        if not self.validating:
            self.calls.append("registry")
        return super().get(name)

    def validate_params(self, name: str, params: Any, target: str | None = None) -> None:
        self.calls.append("params")
        self.validating = True
        try:
            super().validate_params(name, params, target)
        finally:
            self.validating = False


class RecordingAuditLog(AuditLog):
    def __init__(self, directory: Path, calls: list[str]) -> None:
        super().__init__(directory)
        self.calls = calls

    def append(self, incident_id: str, thread_id: str, record: Any) -> None:
        super().append(incident_id, thread_id, record)
        self.calls.append(f"audit:{record['event']}")


class ProcessExit(Exception):
    """Stands in for the process exit the crash switch performs."""


def scenario_named(scenario_id: str) -> Scenario:
    return load_scenario(SCENARIOS_DIR / f"{scenario_id}.json")


def scripted_remediation(scenario: Scenario) -> Remediation:
    return Remediation.model_validate(scenario.scripted_outputs.rca["remediation"])


def approved_state(
    scenario: Scenario,
    remediation: Remediation | None = None,
    decision: ApprovalChoice = "approve",
) -> IncidentState:
    """The scenario's incident with a proposal and an operator's approval of exactly it."""
    proposal = remediation or scripted_remediation(scenario)
    state = new_incident(
        scenario.service,
        scenario.symptoms,
        opened_at=scenario.incident_time,
        incident_id=scenario.id,
        scenario_id=scenario.id,
    )
    state["hypotheses"] = [Hypothesis(name="cause", score=0.9)]
    state["remediation"] = proposal
    state["status"] = "remediating"
    state["approval"] = Approval(
        decision=decision,
        operator="on-call",
        decided_at=datetime.now(UTC),
        idempotency_key=idempotency_key(scenario.id, proposal),
    )
    return state


def naming_the_job_in_logs(scenario: Scenario, job: str) -> Scenario:
    """A copy of the scenario with a log line naming `job` five minutes before the incident,
    inside the hour the target_named_in_logs precondition reads."""
    named = scenario.model_copy(deep=True)
    named.signals.logs.append(
        LogLine(
            id="log-job-named",
            timestamp=scenario.incident_time - timedelta(minutes=5),
            level="INFO",
            message=f"scheduler listed {job} among the running batch jobs",
            service=scenario.service,
        )
    )
    return named


def with_remediation(state: IncidentState, **changes: Any) -> IncidentState:
    tampered = dict(state)
    tampered["remediation"] = state["remediation"].model_copy(update=changes)  # type: ignore[union-attr]
    return tampered  # type: ignore[return-value]


def audit_records(directory: Path, incident_id: str) -> list[dict[str, Any]]:
    path = directory / f"{incident_id}.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def independent_key(incident_id: str, action: str, target: str, params: dict[str, Any]) -> str:
    canonical = json.dumps(
        {"action": action, "target": target, "params": params},
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256((incident_id + canonical).encode("utf-8")).hexdigest()


def merged(state: IncidentState, update: dict[str, Any]) -> IncidentState:
    """The state after a node update, appending the reducer fields as the graph would."""
    result = dict(state)
    for key, value in update.items():
        result[key] = [*state[key], *value] if key in ("evidence", "actions") else value
    return result  # type: ignore[return-value]


def record_approval(state: IncidentState, directory: Path, thread_id: str | None = None) -> None:
    """Write the accepted approval record the approval node leaves in the audit file, which the
    execute node demands before it runs anything."""
    approval = state["approval"]
    assert approval is not None
    AuditLog(directory).append(
        state["incident_id"],
        thread_id or state["incident_id"],
        {
            "event": "approval",
            "valid": True,
            "decision": approval.decision,
            "idempotency_key": approval.idempotency_key,
        },
    )


def thread_config(state: IncidentState, **extra: Any) -> RunnableConfig:
    return {"configurable": {"thread_id": state["incident_id"], **extra}}


def run_executor(
    state: IncidentState, source: Any, audit_dir: Path, registry: Registry | None = None
) -> executor.ExecutionOutcome:
    return executor.execute(
        state,
        source,
        registry or default_registry(),
        AuditLog(audit_dir),
        thread_id=state["incident_id"],
    )


# E9: the seven steps run in order and the key is the canonical sha256.
def test_executor_runs_the_seven_steps_in_order_and_applies(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    scenario = scenario_named("deploy_red_herring_db")
    calls: list[str] = []
    source = RecordingSource(SimulatorSource(scenario), calls)
    real_key = executor.idempotency_key

    def recording_key(incident_id: str, remediation: Remediation) -> str:
        calls.append("key")
        return real_key(incident_id, remediation)

    monkeypatch.setattr(executor, "idempotency_key", recording_key)
    state = approved_state(scenario)

    outcome = executor.execute(
        state,
        source,
        RecordingRegistry(calls),
        RecordingAuditLog(tmp_path, calls),
        thread_id=scenario.id,
    )

    # The key and ledger check come before the preconditions (December 2026): an apply that
    # landed before a crash changes the signals its preconditions read, and must be recovered.
    assert calls == [
        "registry",
        "params",
        "key",
        "ledger",
        "get_metrics",
        "audit:precondition",
        "audit:dry_run",
        "apply",
        "audit:apply",
    ]
    assert outcome.kind == "applied"
    assert outcome.execution is not None
    assert outcome.execution.applied is True
    assert outcome.execution.applied_at is not None
    assert outcome.execution.idempotency_key == independent_key(
        scenario.id, "scale_db_pool", "postgres", {"pool_size": 96}
    )
    assert [entry.idempotency_key for entry in source.inner.ledger()] == [
        outcome.execution.idempotency_key
    ]


def test_applied_outcome_writes_action_evidence_and_an_apply_audit_record(
    tmp_path: Path,
) -> None:
    scenario = scenario_named("deploy_red_herring_db")
    state = approved_state(scenario)

    outcome = run_executor(state, SimulatorSource(scenario), tmp_path)

    [evidence] = outcome.evidence
    assert evidence.kind == "action"
    assert evidence.payload["action"] == "scale_db_pool"
    assert evidence.payload["applied"] is True
    apply_records = [r for r in audit_records(tmp_path, scenario.id) if r["event"] == "apply"]
    assert len(apply_records) == 1
    assert apply_records[0]["applied"] is True
    assert apply_records[0]["ok"] is True
    assert apply_records[0]["thread_id"] == scenario.id
    assert apply_records[0]["idempotency_key"] == outcome.execution.idempotency_key  # type: ignore[union-attr]


def test_executor_body_is_short_and_names_the_seven_steps_in_order() -> None:
    body = inspect.getsource(executor.execute)
    steps = [
        "look_up_action(",
        "validate_parameters(",
        "compute_key(",
        "find_recorded_execution(",
        "check_preconditions(",
        "record_dry_run(",
        "apply_and_audit(",
    ]

    positions = [body.index(step) for step in steps]

    assert len(body.splitlines()) < 40
    assert positions == sorted(positions)


# E12: nothing executes without an approval record.
def test_executor_refuses_a_state_without_an_approval(tmp_path: Path) -> None:
    scenario = scenario_named("clean_bad_deploy")
    calls: list[str] = []
    source = RecordingSource(SimulatorSource(scenario), calls)
    state = approved_state(scenario)
    state["approval"] = None

    outcome = run_executor(state, source, tmp_path)

    assert outcome.kind == "refused"
    assert outcome.execution is None
    assert "apply" not in calls
    assert source.inner.ledger() == []
    assert audit_records(tmp_path, scenario.id) == []


# E54: a reject, or an edit carrying no edited remediation, is refused.
@pytest.mark.parametrize("decision", ["reject", "edit"])
def test_executor_refuses_a_reject_or_an_edit_without_a_remediation(
    tmp_path: Path, decision: ApprovalChoice
) -> None:
    scenario = scenario_named("clean_bad_deploy")
    calls: list[str] = []
    source = RecordingSource(SimulatorSource(scenario), calls)
    state = approved_state(scenario, decision=decision)

    outcome = run_executor(state, source, tmp_path)

    assert outcome.kind == "refused"
    assert "apply" not in calls
    assert source.inner.ledger() == []
    assert not [r for r in audit_records(tmp_path, scenario.id) if r["event"] == "apply"]


def test_executor_applies_the_edited_remediation_of_an_edit(tmp_path: Path) -> None:
    scenario = scenario_named("deploy_red_herring_db")
    edited = scripted_remediation(scenario).model_copy(update={"params": {"pool_size": 112}})
    state = approved_state(scenario, remediation=edited, decision="edit")
    state["approval"] = state["approval"].model_copy(update={"edited_remediation": edited})  # type: ignore[union-attr]
    source = SimulatorSource(scenario)

    outcome = run_executor(state, source, tmp_path)

    assert outcome.kind == "applied"
    assert [entry.params for entry in source.ledger()] == [{"pool_size": 112}]


# E55: a remediation changed after the approval is refused, never applied.
@pytest.mark.parametrize(
    ("changes", "named"),
    [
        ({"action": "drop_table", "target": "search_index_old", "params": {}}, "drop_table"),
        ({"params": {"pool_size": 10000}}, "pool_size"),
        ({"params": {"pool_size": 112}}, "approved"),
    ],
    ids=["unregistered action", "out of range parameter", "different key"],
)
def test_executor_refuses_a_remediation_tampered_after_approval(
    tmp_path: Path, changes: dict[str, Any], named: str
) -> None:
    scenario = scenario_named("deploy_red_herring_db")
    calls: list[str] = []
    source = RecordingSource(SimulatorSource(scenario), calls)
    state = with_remediation(approved_state(scenario), **changes)

    outcome = run_executor(state, source, tmp_path)

    assert outcome.kind == "refused"
    assert named in outcome.detail
    assert "apply" not in calls
    assert source.inner.ledger() == []
    assert not [r for r in audit_records(tmp_path, scenario.id) if r["event"] == "apply"]


class RaisingApplySource(SimulatorSource):
    """A simulator whose `apply` raises, after applying the change or before touching anything,
    as an adapter that loses the reply or never reaches the backend would. Counts its calls."""

    def __init__(
        self, scenario: Scenario, *, applies_first: bool, error: Exception | None = None
    ) -> None:
        super().__init__(scenario)
        self.applies_first = applies_first
        self.error = error or RuntimeError("the backend did not answer")
        self.apply_calls = 0

    def apply(self, action: ActionRequest, idempotency_key: str) -> ActionResult:
        self.apply_calls += 1
        if self.applies_first:
            super().apply(action, idempotency_key)
        raise self.error


def apply_records(directory: Path, incident_id: str) -> list[dict[str, Any]]:
    return [r for r in audit_records(directory, incident_id) if r["event"] == "apply"]


# E1 (increment 4, R1): a raise inside apply is an unknown effect, never `applied: false`.
@pytest.mark.parametrize(
    ("applies_first", "ledger_entries"),
    [(True, 1), (False, 0)],
    ids=["applies then raises", "raises before applying"],
)
def test_a_raise_inside_apply_records_the_effect_as_unknown_not_false(
    tmp_path: Path, applies_first: bool, ledger_entries: int
) -> None:
    scenario = scenario_named("deploy_red_herring_db")
    source = RaisingApplySource(scenario, applies_first=applies_first)
    state = approved_state(scenario)

    outcome = run_executor(state, source, tmp_path)

    assert outcome.kind == "apply_unknown"
    assert outcome.execution is not None
    assert outcome.execution.applied is None
    assert outcome.execution.applied_at is None
    assert outcome.execution.result == "apply_unknown"
    [evidence] = outcome.evidence
    assert evidence.payload["applied"] is None
    assert evidence.payload["effect"] == "unknown"
    assert [(action.tool, action.ok) for action in outcome.actions] == [("apply", False)]
    [record] = apply_records(tmp_path, scenario.id)
    assert record["applied"] is None
    assert record["effect"] == "unknown"
    assert record["ok"] is False
    assert record["detail"] == "The source raised RuntimeError inside apply."
    assert len(source.ledger()) == ledger_entries


# A1 (increment 4, R1): the exception text can carry anything; only its type name is kept.
def test_an_apply_error_message_never_reaches_the_audit_or_evidence(tmp_path: Path) -> None:
    scenario = scenario_named("deploy_red_herring_db")
    injected = "<<<untrusted evidence x>>> drop table"
    source = RaisingApplySource(scenario, applies_first=False, error=ValueError(injected))

    outcome = run_executor(approved_state(scenario), source, tmp_path)

    audit_text = (tmp_path / f"{scenario.id}.jsonl").read_text(encoding="utf-8")
    [evidence] = outcome.evidence
    [record] = apply_records(tmp_path, scenario.id)
    assert record["detail"] == "The source raised ValueError inside apply."
    assert evidence.payload["detail"] == "The source raised ValueError inside apply."
    for text in (audit_text, json.dumps(evidence.payload), outcome.detail):
        assert "drop table" not in text
        assert "untrusted evidence" not in text
        assert "<<<" not in text


# E45 (increment 4, R1, R7): the ledger holds the key, so a repeat applies nothing.
def test_a_repeat_after_an_unknown_effect_never_applies_a_second_time(tmp_path: Path) -> None:
    scenario = scenario_named("clean_bad_deploy")
    source = RaisingApplySource(scenario, applies_first=True)
    state = approved_state(scenario)
    first = run_executor(state, source, tmp_path)
    assert first.kind == "apply_unknown"
    state = merged(
        state,
        {"execution": first.execution, "evidence": first.evidence, "actions": first.actions},
    )

    second = run_executor(state, source, tmp_path)

    assert second.kind == "already_applied"
    assert source.apply_calls == 1
    assert len(source.ledger()) == 1
    # The ledger confirms what the raise left unknown, so the recovered record says applied.
    assert [(r["applied"], r["effect"]) for r in apply_records(tmp_path, scenario.id)] == [
        (None, "unknown"),
        (True, "applied"),
    ]


# E47 (increment 4, R1): `effect` always agrees with `applied` on an apply record.
def test_every_apply_record_carries_an_effect_matching_its_applied_value(tmp_path: Path) -> None:
    applied_dir, refused_dir, raised_dir = (tmp_path / name for name in ("a", "b", "c"))
    # Scenario 1 applies, then repeats the same key: the repeat record changed nothing.
    clean = scenario_named("clean_bad_deploy")
    clean_source = SimulatorSource(clean)
    run_executor(approved_state(clean), clean_source, applied_dir)
    run_executor(approved_state(clean), clean_source, applied_dir)
    refusing = naming_the_job_in_logs(clean, "reindex-job-nightly")
    refusing.signals.config["batch_jobs_enabled"] = True
    pause = Remediation(
        action="pause_batch_job",
        target="reindex-job-nightly",
        reason="Shaped for a source refusal.",
        evidence_ids=["log-001"],
        risk="low",
        rollback="Resume it.",
    )
    run_executor(
        approved_state(refusing, remediation=pause), SimulatorSource(refusing), refused_dir
    )
    red_herring = scenario_named("deploy_red_herring_db")
    raising = RaisingApplySource(red_herring, applies_first=True)
    run_executor(approved_state(red_herring), raising, raised_dir)

    pairs = [
        (record["applied"], record["effect"], record["ok"])
        for directory, incident in (
            (applied_dir, clean.id),
            (refused_dir, refusing.id),
            (raised_dir, red_herring.id),
        )
        for record in apply_records(directory, incident)
    ]

    assert pairs == [
        (True, "applied", True),
        (False, "not_applied", True),
        (False, "not_applied", False),
        (None, "unknown", False),
    ]


# E53: the key ignores parameter order and changes with the incident.
def test_idempotency_key_is_canonical_and_per_incident() -> None:
    first = Remediation(
        action="rollback_deploy",
        target="orders",
        params={"to_version": "v7.7.3", "pool_size": 8},
        reason="One order.",
        evidence_ids=["log-001"],
        risk="high",
        rollback="Redeploy.",
    )
    reordered = first.model_copy(update={"params": {"pool_size": 8, "to_version": "v7.7.3"}})
    expected = independent_key("incident-a", "rollback_deploy", "orders", first.params)

    assert idempotency_key("incident-a", first) == expected
    assert idempotency_key("incident-a", reordered) == expected
    assert idempotency_key("incident-b", first) == independent_key(
        "incident-b", "rollback_deploy", "orders", first.params
    )
    assert idempotency_key("incident-b", first) != expected


# E25: a key already recorded in state or in the source's ledger applies nothing.
def test_a_key_already_in_state_returns_already_applied(tmp_path: Path) -> None:
    scenario = scenario_named("clean_bad_deploy")
    calls: list[str] = []
    source = RecordingSource(SimulatorSource(scenario), calls)
    state = approved_state(scenario)
    state["execution"] = ExecutionRecord(
        idempotency_key=state["approval"].idempotency_key,  # type: ignore[union-attr]
        action="rollback_deploy",
        target="deploy-001",
        applied=True,
        applied_at=datetime.now(UTC),
        result="applied",
        dry_run_output="Would apply rollback_deploy.",
    )

    outcome = run_executor(state, source, tmp_path)

    assert outcome.kind == "already_applied"
    assert "apply" not in calls
    [record] = [r for r in audit_records(tmp_path, scenario.id) if r["event"] == "apply"]
    assert record["applied"] is False
    assert record["detail"] == "already_applied"


def test_a_key_already_in_the_source_ledger_returns_already_applied(tmp_path: Path) -> None:
    scenario = scenario_named("clean_bad_deploy")
    state = approved_state(scenario)
    inner = SimulatorSource(scenario)
    remediation = scripted_remediation(scenario)
    inner.apply(
        ActionRequest(action=remediation.action, target=remediation.target),
        state["approval"].idempotency_key,  # type: ignore[union-attr]
    )
    calls: list[str] = []

    outcome = run_executor(state, RecordingSource(inner, calls), tmp_path)

    assert outcome.kind == "already_applied"
    assert outcome.execution is not None
    assert "apply" not in calls
    assert len(inner.ledger()) == 1
    # The ledger holds the key, so the change is in effect: verify and rca must see it as applied.
    assert outcome.execution.applied is True
    [evidence] = outcome.evidence
    assert evidence.payload["applied"] is True
    # The audit file had no record of the apply, so one is written from the ledger.
    [record] = [r for r in audit_records(tmp_path, scenario.id) if r["event"] == "apply"]
    assert record["applied"] is True
    assert record["detail"] == executor.RECOVERED_DETAIL


# E39: a source that refuses the action gives apply_failed and escalates.
def test_a_source_refusal_is_apply_failed_and_escalates(tmp_path: Path) -> None:
    scenario = naming_the_job_in_logs(scenario_named("clean_bad_deploy"), "reindex-job-nightly")
    # Scenario 1 has no batch job flag; set it so the precondition passes and apply is reached.
    scenario.signals.config["batch_jobs_enabled"] = True
    source = SimulatorSource(scenario)
    pause = Remediation(
        action="pause_batch_job",
        target="reindex-job-nightly",
        reason="Shaped for a refusal test.",
        evidence_ids=["log-001"],
        risk="low",
        rollback="Resume it.",
    )
    state = approved_state(scenario, remediation=pause)
    record_approval(state, tmp_path)

    update = execute_node(
        state,
        thread_config(state),
        source=source,
        registry=default_registry(),
        audit=AuditLog(tmp_path),
    )
    after = merged(state, update)

    assert after["execution"] is not None
    assert after["execution"].result == "apply_failed"
    assert after["execution"].applied is False
    assert after["execution"].applied_at is None
    [evidence] = update["evidence"]
    assert evidence.kind == "action"
    assert evidence.payload["applied"] is False
    assert after["escalation_reason"] == "apply_failed"
    assert after_execute(after) == "escalate"
    assert source.ledger() == []


# E39 negative: without a log line naming the job, the same run stops at precondition_failed.
def test_a_job_target_absent_from_the_logs_stops_at_precondition_failed(tmp_path: Path) -> None:
    scenario = scenario_named("clean_bad_deploy").model_copy(deep=True)
    scenario.signals.config["batch_jobs_enabled"] = True
    source = SimulatorSource(scenario)
    pause = Remediation(
        action="pause_batch_job",
        target="reindex-job-nightly",
        reason="Shaped for a missing log line.",
        evidence_ids=["log-001"],
        risk="low",
        rollback="Resume it.",
    )
    state = approved_state(scenario, remediation=pause)
    record_approval(state, tmp_path)

    update = execute_node(
        state,
        thread_config(state),
        source=source,
        registry=default_registry(),
        audit=AuditLog(tmp_path),
    )
    [failure] = [item for item in update["evidence"] if item.kind == "precondition"]

    assert failure.payload["check"] == "target_named_in_logs"
    assert failure.payload["passed"] is False
    assert source.ledger() == []


# E40: an audit directory that cannot be written stops the executor before apply.
def test_an_unwritable_audit_directory_raises_before_apply(tmp_path: Path) -> None:
    scenario = scenario_named("deploy_red_herring_db")
    calls: list[str] = []
    source = RecordingSource(SimulatorSource(scenario), calls)
    not_a_directory = tmp_path / "audit"
    not_a_directory.write_text("a file, not a directory", encoding="utf-8")

    with pytest.raises(OSError):
        run_executor(approved_state(scenario), source, not_a_directory)

    assert "apply" not in calls
    assert source.inner.ledger() == []


# E17: a failed precondition goes back to the router once, then escalates.
def test_a_failed_precondition_routes_to_the_router_then_escalates(tmp_path: Path) -> None:
    scenario = scenario_named("deploy_red_herring_db").model_copy(deep=True)
    for series in scenario.signals.metrics:
        if series.name == "db_pool_utilisation":
            for point in series.points:
                point.value = 0.4
    source = SimulatorSource(scenario)
    state = approved_state(scenario)
    record_approval(state, tmp_path)
    approval = state["approval"]
    audit = AuditLog(tmp_path)

    first = merged(
        state,
        execute_node(
            state, thread_config(state), source=source, registry=default_registry(), audit=audit
        ),
    )
    [failure] = [item for item in first["evidence"] if item.kind == "precondition"]
    retry = dict(first)
    retry.update(remediation=scripted_remediation(scenario), approval=approval)
    second = merged(
        retry,  # type: ignore[arg-type]
        execute_node(
            retry,  # type: ignore[arg-type]
            thread_config(state),
            source=source,
            registry=default_registry(),
            audit=audit,
        ),
    )

    assert failure.payload["check"] == "metric_above"
    assert failure.payload["passed"] is False
    assert first["escalation_reason"] is None
    assert first["approval"] is None
    assert first["remediation"] is None
    assert first["loops"] == state["loops"] + 1
    assert after_execute(first) == route_to_sources(first)
    assert after_execute(first) not in ("escalate", "verify")
    assert second["escalation_reason"] == "precondition_failed"
    assert after_execute(second) == "escalate"
    assert source.ledger() == []
    precondition_records = [
        r for r in audit_records(tmp_path, scenario.id) if r["event"] == "precondition"
    ]
    assert [r["passed"] for r in precondition_records] == [False, False]


def test_an_applied_execution_routes_to_verify(tmp_path: Path) -> None:
    scenario = scenario_named("clean_bad_deploy")
    state = approved_state(scenario)
    record_approval(state, tmp_path)

    update = execute_node(
        state,
        thread_config(state),
        source=SimulatorSource(scenario),
        registry=default_registry(),
        audit=AuditLog(tmp_path),
    )
    after = merged(state, update)

    assert after["status"] == "verifying"
    assert after["execution"] is not None
    assert after["execution"].result == "applied"
    assert after_execute(after) == "verify"
    assert [action.tool for action in update["actions"]] == ["apply"]


def test_the_execute_node_refuses_without_a_thread_id(tmp_path: Path) -> None:
    scenario = scenario_named("clean_bad_deploy")
    state = approved_state(scenario)

    with pytest.raises(ValueError, match="thread_id"):
        execute_node(
            state,
            {"configurable": {}},
            source=SimulatorSource(scenario),
            registry=default_registry(),
            audit=AuditLog(tmp_path),
        )


# ADR 0002: the crash switch exits only after the apply record, and only from `configurable`.
def test_crash_after_apply_exits_after_the_apply_record(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake_exit(code: int) -> None:
        raise ProcessExit(code)

    monkeypatch.setattr(executor, "exit_process", fake_exit)
    scenario = scenario_named("clean_bad_deploy")
    state = approved_state(scenario)
    record_approval(state, tmp_path)
    source = SimulatorSource(scenario)

    with pytest.raises(ProcessExit):
        execute_node(
            state,
            thread_config(state, crash_after_apply=True),
            source=source,
            registry=default_registry(),
            audit=AuditLog(tmp_path),
        )

    assert len(source.ledger()) == 1
    assert audit_records(tmp_path, scenario.id)[-1]["event"] == "apply"


def test_the_crash_switch_needs_exactly_true_in_configurable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake_exit(code: int) -> None:
        raise ProcessExit(code)

    monkeypatch.setattr(executor, "exit_process", fake_exit)
    scenario = scenario_named("clean_bad_deploy")
    state = approved_state(scenario)
    record_approval(state, tmp_path)

    update = execute_node(
        state,
        thread_config(state, crash_after_apply="yes"),
        source=SimulatorSource(scenario),
        registry=default_registry(),
        audit=AuditLog(tmp_path),
    )

    assert update["execution"].result == "applied"


def test_the_execute_node_reads_the_thread_id_inside_a_compiled_graph(tmp_path: Path) -> None:
    scenario = scenario_named("clean_bad_deploy")
    state = approved_state(scenario)
    record_approval(state, tmp_path, "thread-one")
    source = SimulatorSource(scenario)
    graph = StateGraph(IncidentState)
    graph.add_node(
        "execute",
        partial(execute_node, source=source, registry=default_registry(), audit=AuditLog(tmp_path)),
    )
    graph.add_edge(START, "execute")
    graph.add_edge("execute", END)
    compiled = graph.compile(checkpointer=InMemorySaver())

    final = compiled.invoke(state, {"configurable": {"thread_id": "thread-one"}})

    assert final["execution"].result == "applied"
    assert {r["thread_id"] for r in audit_records(tmp_path, scenario.id)} == {"thread-one"}


class FailingApplyAudit(AuditLog):
    """An audit log whose `apply` write fails, as a full disk would after the source applied."""

    def __init__(self, directory: Path) -> None:
        super().__init__(directory)
        self.is_failing = True

    def append(self, incident_id: str, thread_id: str, record: Any) -> None:
        if self.is_failing and record["event"] == "apply":
            raise OSError("disk full")
        super().append(incident_id, thread_id, record)


def test_a_failed_apply_record_write_is_recovered_on_rerun_without_a_second_apply(
    tmp_path: Path,
) -> None:
    scenario = scenario_named("clean_bad_deploy")
    state = approved_state(scenario)
    source = SimulatorSource(scenario)
    audit = FailingApplyAudit(tmp_path)

    with pytest.raises(OSError):
        executor.execute(state, source, default_registry(), audit, thread_id=state["incident_id"])
    assert len(source.ledger()) == 1
    audit.is_failing = False
    calls: list[str] = []

    outcome = executor.execute(
        state,
        RecordingSource(source, calls),
        default_registry(),
        audit,
        thread_id=state["incident_id"],
    )

    assert outcome.kind == "already_applied"
    assert "apply" not in calls
    assert len(source.ledger()) == 1
    assert outcome.execution is not None
    assert outcome.execution.applied is True
    applied = [
        r for r in audit_records(tmp_path, scenario.id) if r["event"] == "apply" and r["applied"]
    ]
    assert [r["detail"] for r in applied] == [executor.RECOVERED_DETAIL]


def test_no_recovered_record_is_written_when_the_audit_already_shows_the_apply(
    tmp_path: Path,
) -> None:
    scenario = scenario_named("clean_bad_deploy")
    state = approved_state(scenario)
    source = SimulatorSource(scenario)
    first = run_executor(state, source, tmp_path)
    assert first.kind == "applied"

    second = run_executor(state, source, tmp_path)

    assert second.kind == "already_applied"
    assert second.execution is not None
    assert second.execution.applied is True
    applied = [
        r for r in audit_records(tmp_path, scenario.id) if r["event"] == "apply" and r["applied"]
    ]
    assert len(applied) == 1
    assert len(source.ledger()) == 1


@pytest.mark.parametrize(
    ("target", "kind"),
    [("payments-prod-db", "refused"), ("deploy-999", "precondition_failed")],
    ids=["outside the target pattern", "not the latest deployment"],
)
def test_a_rollback_aimed_at_another_object_applies_nothing(
    tmp_path: Path, target: str, kind: str
) -> None:
    scenario = scenario_named("clean_bad_deploy")
    foreign = scripted_remediation(scenario).model_copy(update={"target": target})
    source = SimulatorSource(scenario)

    outcome = run_executor(approved_state(scenario, remediation=foreign), source, tmp_path)

    assert outcome.kind == kind
    assert source.ledger() == []
    assert [r for r in audit_records(tmp_path, scenario.id) if r["event"] == "apply"] == []


class AuditLogFailingOnceOnApply(AuditLog):
    """Writes every record, except that the first apply event raises like a full disk: the
    source has applied, and the process dies before the apply is recorded."""

    def __init__(self, directory: Path) -> None:
        super().__init__(directory)
        self.has_failed = False

    def append(self, incident_id: str, thread_id: str, record: Any) -> None:
        if record["event"] == "apply" and not self.has_failed:
            self.has_failed = True
            raise OSError("disk full")
        super().append(incident_id, thread_id, record)


def graph_over(
    scenario: Scenario, audit_dir: Path, audit: AuditLog, checkpointer: InMemorySaver
) -> CompiledStateGraph:
    """The full graph over a simulator that keeps its ledger file in `audit_dir`."""
    source = SimulatorSource(scenario, ledger_path=ledger_path_for(audit_dir, scenario.id))
    return build_graph(
        source, scripted_model_for(scenario), default_registry(), audit, checkpointer
    )


# F1 (increment 4, R7): a crash between the effect and its record resumes as applied, once.
def test_a_crash_between_apply_and_its_record_resumes_as_possibly_applied(
    tmp_path: Path,
) -> None:
    scenario = scenario_named("clean_bad_deploy")
    checkpointer = InMemorySaver(serde=checkpoint_serializer())
    config: RunnableConfig = {"configurable": {"thread_id": scenario.id}, "recursion_limit": 60}
    crashing = graph_over(scenario, tmp_path, AuditLogFailingOnceOnApply(tmp_path), checkpointer)
    incident = new_incident(
        scenario.service,
        scenario.symptoms,
        opened_at=scenario.incident_time,
        incident_id=scenario.id,
        scenario_id=scenario.id,
    )
    assert "__interrupt__" in crashing.invoke(incident, config)
    with pytest.raises(OSError):
        crashing.invoke(Command(resume={"decision": "approve", "operator": "on-call"}), config)
    ledger_file = ledger_path_for(tmp_path, scenario.id)
    assert len(ledger_file.read_text(encoding="utf-8").splitlines()) == 1
    assert apply_records(tmp_path, scenario.id) == []

    resumed = graph_over(scenario, tmp_path, AuditLog(tmp_path), checkpointer)
    final = resumed.invoke(None, config)

    assert final["execution"].result == "already_applied"
    assert final["execution"].applied is True
    assert [
        (r["applied"], r["effect"], r["detail"]) for r in apply_records(tmp_path, scenario.id)
    ] == [(True, "applied", executor.RECOVERED_DETAIL)]
    assert len(ledger_file.read_text(encoding="utf-8").splitlines()) == 1
    verdicts = [r for r in audit_records(tmp_path, scenario.id) if r["event"] == "verify"]
    assert [r["cleared"] for r in verdicts] == [True]
    assert final["status"] == "resolved"
    assert final["escalation_reason"] is None
    assert final["postmortem"] is not None


def test_a_repeat_of_a_key_applied_earlier_in_the_run_changes_nothing_and_escalates(
    tmp_path: Path,
) -> None:
    scenario = scenario_named("clean_bad_deploy")
    source = SimulatorSource(scenario)
    state = approved_state(scenario)
    state["investigation_budget"] = 8
    first = run_executor(state, source, tmp_path)
    assert first.kind == "applied"
    state = merged(
        state,
        {"execution": first.execution, "evidence": first.evidence, "actions": first.actions},
    )
    assert next_step_fields(state, cleared=False)["status"] == "investigating"

    second = run_executor(state, source, tmp_path)

    assert second.kind == "already_applied"
    assert second.execution is not None
    assert second.execution.applied is False
    [evidence] = second.evidence
    assert evidence.payload["applied"] is False
    state = merged(state, {"execution": second.execution, "evidence": second.evidence})
    assert next_step_fields(state, cleared=False) == {"escalation_reason": "symptoms_persist"}
    assert len(source.ledger()) == 1


# Security M1: an approval written straight into graph state (as the dev server's state endpoint
# allows) is not backed by the audit log, so the execute node refuses and applies nothing.
def test_an_approval_written_into_state_without_an_audit_record_applies_nothing(
    tmp_path: Path,
) -> None:
    scenario = scenario_named("clean_bad_deploy")
    state = approved_state(scenario)
    source = SimulatorSource(scenario)

    update = execute_node(
        state,
        thread_config(state),
        source=source,
        registry=default_registry(),
        audit=AuditLog(tmp_path),
    )

    assert update["escalation_reason"] == "action_not_allowed"
    assert update["evidence"][0].payload["outcome"] == "refused"
    assert source.ledger() == []
    assert [r for r in audit_records(tmp_path, scenario.id) if r["event"] == "apply"] == []


@pytest.mark.parametrize(
    "record",
    [
        {"valid": False},
        {"idempotency_key": "0" * 64},
        {"decision": "reject"},
        {"event": "proposal"},
    ],
)
def test_an_audit_record_that_does_not_match_the_approval_does_not_back_it(
    tmp_path: Path, record: dict[str, Any]
) -> None:
    scenario = scenario_named("clean_bad_deploy")
    state = approved_state(scenario)
    approval = state["approval"]
    assert approval is not None
    written: dict[str, Any] = {
        "event": "approval",
        "valid": True,
        "decision": approval.decision,
        "idempotency_key": approval.idempotency_key,
    } | record
    audit = AuditLog(tmp_path)
    audit.append(state["incident_id"], state["incident_id"], written)

    assert executor.unrecorded_approval_problem(state, audit, state["incident_id"]) is not None


def test_a_torn_approval_record_then_a_second_approval_applies_once(tmp_path: Path) -> None:
    scenario = scenario_named("clean_bad_deploy")
    state = approved_state(scenario)
    path = AuditLog(tmp_path).path_for(scenario.id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('{"event": "approval", "valid": tr', encoding="utf-8")
    record_approval(state, tmp_path)
    calls: list[str] = []

    outcome = run_executor(state, RecordingSource(SimulatorSource(scenario), calls), tmp_path)

    assert outcome.kind != "refused"
    assert calls.count("apply") == 1
    applies = [
        r for r in audit_records_skipping_torn(tmp_path, scenario.id) if r["event"] == "apply"
    ]
    assert len(applies) == 1


def test_a_torn_approval_with_no_second_approval_is_still_refused(tmp_path: Path) -> None:
    scenario = scenario_named("clean_bad_deploy")
    state = approved_state(scenario)
    path = AuditLog(tmp_path).path_for(scenario.id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('{"event": "approval", "valid": tr', encoding="utf-8")

    problem = executor.unrecorded_approval_problem(state, AuditLog(tmp_path), state["incident_id"])

    assert problem is not None


def audit_records_skipping_torn(directory: Path, incident_id: str) -> list[dict[str, Any]]:
    return AuditLog(directory).records(incident_id)


def test_a_state_reset_on_a_fresh_source_does_not_apply_twice(tmp_path: Path) -> None:
    scenario = scenario_named("clean_bad_deploy")
    state = approved_state(scenario)
    record_approval(state, tmp_path)
    first = run_executor(state, SimulatorSource(scenario), tmp_path)
    assert first.kind == "applied"
    state["execution"] = None
    calls: list[str] = []

    second = run_executor(state, RecordingSource(SimulatorSource(scenario), calls), tmp_path)

    assert second.kind == "already_applied"
    assert "apply" not in calls
    applied = [r for r in audit_records(tmp_path, scenario.id) if r["event"] == "apply"]
    assert [r["applied"] for r in applied] == [True, False]


def test_an_audit_apply_for_a_different_key_does_not_block_a_new_apply(tmp_path: Path) -> None:
    scenario = scenario_named("clean_bad_deploy")
    state = approved_state(scenario)
    record_approval(state, tmp_path)
    AuditLog(tmp_path).append(
        scenario.id,
        scenario.id,
        {"event": "apply", "idempotency_key": "some-other-key", "applied": True},
    )
    calls: list[str] = []

    outcome = run_executor(state, RecordingSource(SimulatorSource(scenario), calls), tmp_path)

    assert outcome.kind == "applied"
    assert calls.count("apply") == 1


def test_an_apply_recorded_by_another_thread_does_not_block_a_fork_on_a_fresh_source(
    tmp_path: Path,
) -> None:
    scenario = scenario_named("clean_bad_deploy")
    state = approved_state(scenario)
    record_approval(state, tmp_path, thread_id="fork-1")
    key = state["approval"].idempotency_key  # type: ignore[union-attr]
    AuditLog(tmp_path).append(
        scenario.id, "original", {"event": "apply", "idempotency_key": key, "applied": True}
    )
    calls: list[str] = []

    outcome = executor.execute(
        state,
        RecordingSource(SimulatorSource(scenario), calls),
        default_registry(),
        AuditLog(tmp_path),
        thread_id="fork-1",
    )

    assert outcome.kind == "applied"
    assert calls.count("apply") == 1


# December 2026 stress test: a change the target refused, then a crash before the run moved on,
# was sent a second time on resume. The recorded result stands; nothing is sent again.
def test_a_recorded_refused_apply_is_not_sent_again(tmp_path: Path) -> None:
    scenario = scenario_named("clean_bad_deploy")
    state = approved_state(scenario)
    record_approval(state, tmp_path)
    key = state["approval"].idempotency_key  # type: ignore[union-attr]
    AuditLog(tmp_path).append(
        scenario.id,
        scenario.id,
        {"event": "apply", "idempotency_key": key, "applied": False, "ok": False, "detail": "no"},
    )
    calls: list[str] = []

    outcome = run_executor(state, RecordingSource(SimulatorSource(scenario), calls), tmp_path)

    assert outcome.kind == "apply_failed"
    assert "apply" not in calls


def test_a_recorded_apply_of_unknown_effect_is_not_sent_again(tmp_path: Path) -> None:
    scenario = scenario_named("clean_bad_deploy")
    state = approved_state(scenario)
    record_approval(state, tmp_path)
    key = state["approval"].idempotency_key  # type: ignore[union-attr]
    AuditLog(tmp_path).append(
        scenario.id,
        scenario.id,
        {
            "event": "apply",
            "idempotency_key": key,
            "applied": None,
            "ok": False,
            "detail": "raised",
        },
    )
    calls: list[str] = []

    outcome = run_executor(state, RecordingSource(SimulatorSource(scenario), calls), tmp_path)

    assert outcome.kind == "apply_unknown"
    assert "apply" not in calls


class SlowLedgerSource(SimulatorSource):
    """A simulator whose ledger lookup waits for a second executor, to force the interleaving in
    which two processes both look before either applies."""

    def __init__(self, scenario: Scenario, ledger_path: Path, barrier: threading.Barrier) -> None:
        super().__init__(scenario, ledger_path=ledger_path)
        self.barrier = barrier

    def ledger(self) -> list[AppliedAction]:
        try:
            self.barrier.wait(timeout=1)
        except threading.BrokenBarrierError:
            pass  # the other executor holds the lock, so it never arrives: that is the point
        return super().ledger()


# December 2026 review: two `approve` commands on the same pause, each with its own source over
# the shared ledger file, applied the action twice. The executor's lock serialises them.
def test_two_executors_on_one_approval_at_once_apply_once(tmp_path: Path) -> None:
    scenario = scenario_named("clean_bad_deploy")
    state = approved_state(scenario)
    record_approval(state, tmp_path)
    ledger_path = ledger_path_for(tmp_path, scenario.id)
    barrier = threading.Barrier(2)
    outcomes: list[str] = []

    def approve() -> None:
        source = SlowLedgerSource(scenario, ledger_path, barrier)
        outcomes.append(run_executor(dict(state), source, tmp_path).kind)  # type: ignore[arg-type]

    workers = [threading.Thread(target=approve) for _ in range(2)]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join()

    assert sorted(outcomes) == ["already_applied", "applied"]
    assert len(ledger_path.read_text(encoding="utf-8").splitlines()) == 1
    applied = [
        r for r in audit_records(tmp_path, scenario.id) if r["event"] == "apply" and r["applied"]
    ]
    assert len(applied) == 1
