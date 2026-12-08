"""The incident state, the Pydantic models it holds, and the citation rule the nodes enforce.

The state is split by who may write it: model nodes write belief fields through validated
model-output schemas, and only graph code writes the control fields named in CONTROL_FIELDS.
"""

import operator
import uuid
from collections.abc import Sequence
from datetime import datetime
from typing import Annotated, Any, Literal, Self, TypedDict

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, WithJsonSchema, model_validator

SNAKE_CASE_NAME = r"^[a-z0-9_]+$"
# A remediation target names a service, deployment or config key; it is never free text.
TARGET_NAME = r"^[a-z0-9_.-]+$"
TARGET_MAX_LENGTH = 64
# Source reads one investigation may make, failed attempts included: twelve window reads plus
# the config read and the read of logs after an older deploy, both added in December 2026.
INITIAL_INVESTIGATION_BUDGET = 14
# Caps on model free text that is printed and re-sent in later prompts.
HYPOTHESIS_NAME_MAX_LENGTH = 80
# The shared root-cause catalogue. Root-cause accuracy is an exact match against a scenario's
# ground truth, so triage and the baseline are shown this list. It holds generic categories,
# including some no scenario uses, so the list gives nothing away.
CAUSE_LABELS: tuple[str, ...] = (
    "recent_deploy_regression",
    "config_change",
    "database_saturation",
    "dependency_timeout",
    "noisy_neighbour",
    "traffic_spike",
    "memory_pressure",
    "cache_eviction",
    "disk_saturation",
    "network_partition",
    "certificate_expiry",
    "late_upstream_partition",
    "upstream_volume_drop",
    "schema_drift",
    "ingestion_job_failure",
)
# One generic sentence per label, so a model can tell apart neighbours such as a job that failed
# and a job that ran before its input arrived.
CAUSE_LABEL_DEFINITIONS: dict[str, str] = {
    "recent_deploy_regression": "a recent deploy changed behaviour and the symptoms follow it",
    "config_change": "a configuration change, not a code deploy, changed behaviour",
    "database_saturation": "the database or its connection pool is at capacity",
    "dependency_timeout": "a downstream service the affected one calls is slow or timing out",
    "noisy_neighbour": "another workload on shared infrastructure is taking the resources",
    "traffic_spike": "request volume rose beyond what the service handles",
    "memory_pressure": "memory exhaustion or garbage collection pauses in the service",
    "cache_eviction": "a cache was lost or evicted and the backing store takes the load",
    "disk_saturation": "disk space or disk I/O is exhausted",
    "network_partition": "hosts cannot reach each other",
    "certificate_expiry": "a TLS certificate expired",
    "late_upstream_partition": (
        "a batch job ran to completion before its upstream input for the period had "
        "arrived, so it succeeded on empty or partial input"
    ),
    "upstream_volume_drop": "the upstream source itself sent far less data than usual",
    "schema_drift": "the shape of the input data changed and the consumer misreads it",
    "ingestion_job_failure": "the ingestion or batch job itself failed, crashed or raised",
}
ESCALATION_SUMMARY_MAX_LENGTH = 1000
MODEL_TEXT_MAX_LENGTH = 2000
# An operator's reject reason reaches the audit file, the checkpoint and the next rca prompt.
APPROVAL_REASON_MAX_LENGTH = 1000

IncidentStatus = Literal[
    "triage",
    "investigating",
    "awaiting_approval",
    "remediating",
    "verifying",
    "resolved",
    "escalated",
    "failed",
]
# `action` is an apply outcome, `precondition` a failed runbook check, `operator` a reject reason.
EvidenceKind = Literal[
    "log", "metric", "deployment", "dependency", "config", "action", "precondition", "operator"
]
OperatorRole = Literal["operator", "on-call", "reviewer"]
# Why the graph handed the incident to a human instead of remediating.
EscalationReason = Literal[
    "budget_exhausted",
    "ambiguous",
    "no_evidence",
    "source_outage",
    "action_not_allowed",
    "no_runbook_action",
    "precondition_failed",
    "apply_failed",
    "symptoms_persist",
    "effect_unknown",
    "model_unusable",
]


class StrictModel(BaseModel):
    """Rejects unknown keys, so a model output cannot smuggle in a field the schema lacks."""

    model_config = ConfigDict(extra="forbid")


# Spelled out because a live model filled these lists with sentences about the symptoms.
EVIDENCE_IDS_DESCRIPTION = (
    "Ids of evidence items shown to you, such as log-003 or metric-error_rate. Never free text."
)


def cause_catalogue() -> str:
    """The catalogue as one prompt sentence: every label with its definition."""
    return "; ".join(f"{label} ({CAUSE_LABEL_DEFINITIONS[label]})" for label in CAUSE_LABELS)


class Hypothesis(StrictModel):
    name: str = Field(min_length=1, max_length=HYPOTHESIS_NAME_MAX_LENGTH)
    score: float = Field(ge=0.0, le=1.0, allow_inf_nan=False)
    supporting_evidence: list[str] = Field(
        default_factory=list, description=EVIDENCE_IDS_DESCRIPTION
    )
    contradicting_evidence: list[str] = Field(
        default_factory=list, description=EVIDENCE_IDS_DESCRIPTION
    )


class Triage(StrictModel):
    """Model output of the triage node."""

    hypotheses: list[Hypothesis] = Field(min_length=1)

    @model_validator(mode="after")
    def check_hypothesis_names_are_distinct(self) -> Self:
        names = [item.name for item in self.hypotheses]
        repeated = sorted({name for name in names if names.count(name) > 1})
        if repeated:
            raise ValueError(f"Hypothesis names must be distinct. Repeated: {repeated}.")
        return self


class RCA(StrictModel):
    label: str = Field(pattern=SNAKE_CASE_NAME)
    explanation: str = Field(min_length=1, max_length=MODEL_TEXT_MAX_LENGTH)
    evidence_ids: list[str] = Field(min_length=1)


ParamValue = str | int | float | bool
PARAMETER_PAIRS_SCHEMA: dict[str, Any] = {
    "type": "array",
    "description": "The action's parameters, one name and value per item.",
    "items": {
        "type": "object",
        "properties": {
            "name": {"type": "string"},
            "value": {"anyOf": [{"type": t} for t in ("string", "integer", "number", "boolean")]},
        },
        "required": ["name", "value"],
        "additionalProperties": False,
    },
}


def parameters_from_pairs(value: Any) -> Any:
    """A list of `{name, value}` pairs as a mapping; anything else is left for the dict check."""
    if not isinstance(value, list):
        return value
    params: dict[str, Any] = {}
    for item in value:
        if not isinstance(item, dict) or set(item) != {"name", "value"}:
            raise ValueError("Each parameter must be an object with exactly a name and a value.")
        if not isinstance(item["name"], str):
            raise ValueError("A parameter name must be text.")
        if item["name"] in params:
            raise ValueError("A parameter name is repeated.")
        params[item["name"]] = item["value"]
    return params


# A mapping in Python and in state; a list of name and value pairs in the JSON schema a model
# answers to, because structured output closes every object schema and an open mapping reached
# the model as an object that may hold no keys.
RemediationParams = Annotated[
    dict[str, ParamValue],
    BeforeValidator(parameters_from_pairs),
    WithJsonSchema(PARAMETER_PAIRS_SCHEMA),
]


class Remediation(StrictModel):
    action: str = Field(pattern=SNAKE_CASE_NAME)
    target: str = Field(pattern=TARGET_NAME, max_length=TARGET_MAX_LENGTH)
    params: RemediationParams = Field(default_factory=dict)
    reason: str = Field(min_length=1)
    evidence_ids: list[str] = Field(min_length=1)
    risk: Literal["low", "medium", "high"]
    rollback: str = Field(min_length=1)


class RcaOutput(StrictModel):
    """Model output of the rca node: re-scored hypotheses and, when one cause stands out, the
    root cause with, when a runbook action fixes it, its remediation. A model that cannot name a
    cause returns both as null; a cause no runbook action fixes comes with a null remediation, so
    the person the incident is handed to still learns the cause."""

    hypotheses: list[Hypothesis] = Field(min_length=1)
    root_cause: RCA | None = None
    remediation: Remediation | None = None

    @model_validator(mode="after")
    def check_no_remediation_without_a_root_cause(self) -> Self:
        if self.root_cause is None and self.remediation is not None:
            raise ValueError("A remediation needs a root_cause; give both or neither.")
        return self


class Escalation(StrictModel):
    """Model output of the escalate node: a hand-off summary for the human."""

    summary: str = Field(min_length=1, max_length=ESCALATION_SUMMARY_MAX_LENGTH)
    evidence_ids: list[str] = Field(default_factory=list)


class Postmortem(StrictModel):
    """Model output of the postmortem node (increment 3 onward)."""

    summary: str = Field(min_length=1, max_length=MODEL_TEXT_MAX_LENGTH)
    timeline: list[str] = Field(default_factory=list)
    root_cause: str = Field(min_length=1)
    evidence_ids: list[str] = Field(min_length=1)
    follow_ups: list[str] = Field(default_factory=list)


class Evidence(StrictModel):
    id: str = Field(min_length=1)
    source: str = Field(min_length=1)
    kind: EvidenceKind
    payload: dict[str, Any]
    collected_at: datetime


class Action(StrictModel):
    """One model or tool call, recorded for cost and latency accounting."""

    tool: str = Field(min_length=1)
    ok: bool
    latency_ms: float = Field(ge=0.0)
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    # Part of `input_tokens` read from, and written to, the prompt cache; priced differently.
    cache_read_tokens: int = Field(default=0, ge=0)
    cache_write_tokens: int = Field(default=0, ge=0)
    # The model id that answered a model call, so its cost can be priced; None for a tool call.
    model: str | None = None
    detail: str | None = None
    # Which try of a retried node this record belongs to, so cost accounting sees every attempt.
    attempt: int = Field(default=1, ge=1)


ApprovalChoice = Literal["approve", "reject", "edit"]


class Approval(StrictModel):
    decision: ApprovalChoice
    operator: OperatorRole  # a role, never a name or email
    edited_remediation: Remediation | None = None
    decided_at: datetime
    # The key of the remediation the operator saw; the executor refuses any other.
    idempotency_key: str = Field(min_length=1)


class ApprovalDecision(StrictModel):
    """The value an operator resumes the approval interrupt with, validated before it is used.

    A reject needs a reason; an edit needs a remediation and is the only decision that may carry
    one, so an approve can never quietly change what runs.
    """

    decision: ApprovalChoice
    # Free text: describe the evidence, not people.
    reason: str | None = Field(default=None, max_length=APPROVAL_REASON_MAX_LENGTH)
    remediation: Remediation | None = None
    operator: OperatorRole = "operator"  # a role, never a name or email

    @model_validator(mode="after")
    def check_fields_fit_the_decision(self) -> Self:
        if self.decision == "reject" and not (self.reason and self.reason.strip()):
            raise ValueError("A reject needs a reason describing the evidence.")
        if self.decision == "edit" and self.remediation is None:
            raise ValueError("An edit needs the edited remediation.")
        if self.decision != "edit" and self.remediation is not None:
            raise ValueError("Only an edit may carry a remediation.")
        return self


class ExecutionRecord(StrictModel):
    idempotency_key: str = Field(min_length=1)
    action: str = Field(pattern=SNAKE_CASE_NAME)
    target: str = Field(pattern=TARGET_NAME, max_length=TARGET_MAX_LENGTH)
    # True when the change is in effect (applied now, or the key was applied before); False after a
    # refusal or failure; None when the source raised inside apply and verify must decide.
    applied: bool | None
    applied_at: datetime | None = None
    result: str
    dry_run_output: str


class IncidentState(TypedDict):
    # identity and input
    incident_id: str
    scenario_id: str | None
    service: str
    symptoms: list[str]
    opened_at: datetime

    # belief: written by model nodes, always as validated model output
    hypotheses: list[Hypothesis]
    root_cause: RCA | None
    remediation: Remediation | None
    postmortem: Postmortem | None
    escalation: Escalation | None

    # evidence: append-only through reducers, so parallel nodes never clobber each other
    evidence: Annotated[list[Evidence], operator.add]
    actions: Annotated[list[Action], operator.add]

    # control: written only by graph code, never by a model call
    status: IncidentStatus
    investigation_budget: int
    loops: int
    approval: Approval | None
    execution: ExecutionRecord | None
    escalation_reason: EscalationReason | None
    # Evidence sources whose every recorded read attempt failed, written by merge.
    unreachable_sources: list[str]
    # Why the last operator answer at the approval interrupt was refused, or None.
    approval_error: str | None


CONTROL_FIELDS = frozenset(
    {
        "status",
        "investigation_budget",
        "loops",
        "approval",
        "execution",
        "escalation_reason",
        "unreachable_sources",
        "approval_error",
    }
)
MODEL_OUTPUT_SCHEMAS: tuple[type[BaseModel], ...] = (Triage, RcaOutput, Postmortem, Escalation)


class CitationError(Exception):
    """A model output cited no evidence, or an id absent from the state's evidence.

    Deliberately not a ValueError, so the graph's retry policy names it explicitly.
    """


def new_incident(
    service: str,
    symptoms: list[str],
    *,
    opened_at: datetime,
    incident_id: str | None = None,
    scenario_id: str | None = None,
) -> IncidentState:
    """A fresh state in triage with the full investigation budget.

    `opened_at` must be timezone-aware: evidence windows are computed from it.
    """
    if opened_at.tzinfo is None:
        raise ValueError("opened_at must be timezone-aware, for example 2026-03-10T10:30:00Z.")
    return IncidentState(
        incident_id=incident_id or uuid.uuid4().hex,
        scenario_id=scenario_id,
        service=service,
        symptoms=list(symptoms),
        opened_at=opened_at,
        hypotheses=[],
        root_cause=None,
        remediation=None,
        postmortem=None,
        escalation=None,
        evidence=[],
        actions=[],
        status="triage",
        investigation_budget=INITIAL_INVESTIGATION_BUDGET,
        loops=0,
        approval=None,
        execution=None,
        escalation_reason=None,
        unreachable_sources=[],
        approval_error=None,
    )


def assert_cited(ids: Sequence[str], evidence: Sequence[Evidence]) -> None:
    """Raise CitationError unless `ids` is non-empty and every id names an item in `evidence`."""
    if not ids:
        raise CitationError("The output cites no evidence; at least one evidence id is required.")
    known_ids = {item.id for item in evidence}
    unknown_ids = [cited for cited in ids if cited not in known_ids]
    if unknown_ids:
        raise CitationError(
            f"The output cites evidence ids not present in state: {', '.join(unknown_ids)}."
        )


# Evidence read from the system under investigation, as opposed to items the graph writes itself
# (an operator's reason, an apply, a precondition result, a verify reading).
OBSERVED_EVIDENCE_KINDS: frozenset[str] = frozenset(
    {"log", "metric", "deployment", "dependency", "config"}
)


def assert_cites_observed(ids: Sequence[str], evidence: Sequence[Evidence]) -> None:
    """Raise CitationError unless at least one of `ids` names evidence read from the system.

    A cause or a fix resting only on the graph's own records (an operator's note, an earlier
    apply) is not a diagnosis. Call after `assert_cited`, which checks every id exists."""
    observed = {item.id for item in evidence if item.kind in OBSERVED_EVIDENCE_KINDS}
    if not any(cited in observed for cited in ids):
        raise CitationError(
            "The output must cite at least one log, metric, deployment, dependency or config "
            "item read from the system."
        )
