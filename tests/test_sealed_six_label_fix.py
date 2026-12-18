"""The label miss sealed scoring 6 (December 2026, frozen commit 0eefac4) found, pinned here.

s15: a nightly export failed while the object store was down for planned maintenance. The store
was healthy again hours before the page. The agent reran the job, which was right, but named the
cause `dependency_timeout`. A dependency that has recovered is not what is left to fix; the job
that failed is, so the cause is `ingestion_job_failure`. The rule is applied in code after the
model answers, so no prompt changes.
"""

from datetime import UTC, datetime

from agentops.nodes.rca import name_the_failed_job
from agentops.state import RCA, Evidence, Hypothesis, RcaOutput, Remediation

AT = datetime(2031, 4, 15, 6, 30, tzinfo=UTC)


def dependency(name: str, status: str) -> Evidence:
    return Evidence(
        id=f"dep-{name}",
        source="dependencies",
        kind="dependency",
        payload={"id": f"dep-{name}", "name": name, "status": status},
        collected_at=AT,
    )


def applied_for(cause: str) -> Evidence:
    return Evidence(
        id="action-001",
        source="actions",
        kind="action",
        payload={"action": "circuit_break_dependency", "applied": True, "for_cause": cause},
        collected_at=AT,
    )


def answer(label: str = "dependency_timeout", action: str = "rerun_partition") -> RcaOutput:
    return RcaOutput(
        hypotheses=[
            Hypothesis(name="ingestion_job_failure", score=0.6),
            Hypothesis(name="late_upstream_partition", score=0.05),
            Hypothesis(name="dependency_timeout", score=0.92, supporting_evidence=["log-004"]),
        ],
        root_cause=RCA(label=label, explanation="The export failed.", evidence_ids=["log-004"]),
        remediation=Remediation(
            action=action,
            target="plant_orders_export",
            params={"partition": "2031-04-14"},
            reason="Rerun the failed export.",
            evidence_ids=["log-004"],
            risk="low",
            rollback="None needed.",
        ),
    )


def scores(output: RcaOutput) -> dict[str, float]:
    return {item.name: item.score for item in output.hypotheses}


def test_a_rerun_behind_a_recovered_dependency_is_a_job_failure() -> None:
    evidence = [dependency("object-store", "healthy"), dependency("postgres", "healthy")]

    settled = name_the_failed_job(answer(), evidence)

    assert settled.root_cause is not None
    assert settled.root_cause.label == "ingestion_job_failure"
    assert scores(settled) == {
        "ingestion_job_failure": 0.92,
        "late_upstream_partition": 0.05,
        "dependency_timeout": 0.6,
    }
    assert settled.remediation == answer().remediation


def test_the_job_failure_is_added_when_triage_never_named_it() -> None:
    given = answer()
    given = given.model_copy(update={"hypotheses": given.hypotheses[1:]})

    settled = name_the_failed_job(given, [dependency("object-store", "healthy")])

    assert scores(settled)["ingestion_job_failure"] == 0.92
    assert scores(settled)["dependency_timeout"] == 0.6
    added = next(h for h in settled.hypotheses if h.name == "ingestion_job_failure")
    assert added.supporting_evidence == ["log-004"]


def test_a_dependency_that_is_still_down_keeps_its_label() -> None:
    evidence = [dependency("object-store", "degraded"), dependency("postgres", "healthy")]

    assert name_the_failed_job(answer(), evidence) == answer()


def test_no_dependency_reading_keeps_the_label() -> None:
    assert name_the_failed_job(answer(), []) == answer()


def test_a_dependency_fault_already_acted_on_keeps_its_label() -> None:
    evidence = [dependency("object-store", "healthy"), applied_for("dependency_timeout")]

    assert name_the_failed_job(answer(), evidence) == answer()


def test_other_labels_and_other_actions_are_left_alone() -> None:
    evidence = [dependency("object-store", "healthy")]
    late = answer(label="late_upstream_partition")
    breaker = answer(action="circuit_break_dependency")

    assert name_the_failed_job(late, evidence) == late
    assert name_the_failed_job(breaker, evidence) == breaker
