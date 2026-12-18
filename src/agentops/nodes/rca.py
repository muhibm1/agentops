"""The rca node: re-scores the triage hypotheses and, when one cause stands out, names it with one
remediation. The graph, not the model, decides whether that is clear enough to act on: an
ambiguous result, an open hypothesis only an unreachable source could settle, or an action the
runbook does not declare, escalates. Every proposal is written to the audit log."""

import json
from collections.abc import Sequence
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.runnables import RunnableConfig

from agentops.actions.audit import AuditLog
from agentops.actions.registry import (
    ParameterError,
    Registry,
    describe_actions,
    idempotency_key,
)
from agentops.nodes import (
    UNTRUSTED_DATA_RULE,
    ask_model,
    fence_markers,
    fence_rule,
    neutralise_delimiters,
    new_fence_nonce,
    run_thread_id,
)
from agentops.nodes.router import OPEN_HYPOTHESIS_MIN_SCORE, deciding_sources
from agentops.state import (
    CAUSE_LABELS,
    CitationError,
    EscalationReason,
    Evidence,
    Hypothesis,
    IncidentState,
    RcaOutput,
    Remediation,
    assert_cited,
    assert_cites_observed,
    cause_catalogue,
)

# The two best hypotheses must differ by at least this much, or the cause is ambiguous.
AMBIGUITY_MARGIN = 0.15

RCA_INSTRUCTIONS = (
    "You are the root-cause step of an incident investigation. Re-score every hypothesis you "
    "were given between 0 and 1 in light of the evidence, keeping each name exactly as it is and "
    "citing the evidence ids that support or contradict it. The hypotheses were named from the "
    "symptoms alone, before any evidence: if the evidence shows a cause they do not name, add it "
    f"as a hypothesis with one of these labels, citing that evidence: {cause_catalogue()}. "
    "A score ranks what to act on first; it is not the chance that a cause is real. When more "
    "than one cause is real and one follows from another, the root cause is the one the others "
    "follow from. When they are independent, the root cause is the one behind the first "
    "symptom reported, whichever began first. When a disk the failing operations use is itself "
    "at its limit (I/O utilisation at or near 100%, or out of space), the root cause is "
    "disk_saturation, even when another workload filled it; noisy_neighbour is another "
    "workload competing for shared CPU, memory, network or host I/O wait while no disk is at "
    "its limit. A deploy is the root cause only when the symptoms begin soon after it; a fault "
    "that grows for hours from a change made long before is named by its mechanism (for "
    "example memory_pressure or disk_saturation), and the deploy is evidence for it. "
    "Score the root cause 0.9 or above and every "
    "other fault 0.6 or below, since those are handled after the root cause's fix is "
    "verified. Two scores within "
    "0.15 of each other mean you cannot tell which is the cause, and the incident is handed to "
    "a person instead. "
    "If one cause stands out, set root_cause with its "
    "label set to the name of the highest-scored hypothesis, copied exactly. If a runbook action "
    "fixes that cause, also propose one remediation whose target is a name copied exactly from "
    "the evidence. If no runbook action fixes it but one clears a fault that follows from it "
    "and directly produces the reported symptoms (for example a saturated connection pool, "
    "with requests waiting, behind a cache that is refilling), propose that action and keep "
    "the root cause's label. If no runbook action does either, give the root cause and set "
    "remediation to null: the incident goes to a person with the cause named, which is the "
    "right outcome, not a failure; never propose an action that clears neither the cause nor "
    "the fault that produces the symptoms. An action whose 'runs only when' condition the "
    "evidence shows is not met (for example a rollback of a deployment older than its limit) "
    "will be refused, so treat it as no action. Both must cite the ids of "
    "the evidence items that support them, and only those ids. Give both as null only when no "
    "cause stands out. "
    "A cause listed under 'Causes already acted on' has its fix in effect. If symptoms remain "
    "and the first symptom reported is gone, the acted-on cause is still the incident's root "
    "cause, whether what remains follows from it (a job that failed while it was active, a "
    "backlog it left) or is a second, independent fault: keep its label and score, score the "
    "remaining fault 0.6 or below, and propose the runbook action that clears the remaining "
    "fault. If the first symptom reported is still there and an independent fault explains it, "
    "that fault is the root cause: name it and score the acted-on cause 0.6 or below. Never give "
    "an acted-on cause as the root cause with no remediation unless the evidence shows its fix "
    "did not take. "
)


def rca_stable_instructions() -> str:
    """The cached system block, the same for every prompt."""
    return f"{RCA_INSTRUCTIONS}{UNTRUSTED_DATA_RULE}"


class RcaConsistencyError(CitationError):
    """The re-scored hypotheses or the root cause label contradict the triage hypotheses.

    A `CitationError` subclass, so the model-node retry policy already covers it.
    """


def rca(
    state: IncidentState,
    config: RunnableConfig,
    *,
    model: BaseChatModel,
    registry: Registry,
    audit: AuditLog,
) -> dict[str, Any]:
    """Ask the model to re-score the hypotheses and propose a cause and remediation.

    Raises `CitationError` for a cited id not in state, `RcaConsistencyError` when the names
    differ from triage or the label is not the top-scored name, and ValueError without a thread
    id. An ambiguous or unsettled result writes no cause or remediation, only the reason for
    escalate; a proposal outside the runbook is kept so escalate can name it.
    """
    thread_id = run_thread_id(config, "rca")
    nonce = new_fence_nonce()
    human_prompt = rca_human_prompt(state, nonce, registry)

    result, action = ask_model(
        model,
        RcaOutput,
        rca_stable_instructions(),
        human_prompt,
        fence_sentence=fence_rule(nonce),
    )

    check_citations(result, state["evidence"])
    check_consistent_with_triage(result, state)
    result = name_the_failed_job(result, state["evidence"])
    if result.remediation is not None:
        audit.append(
            state["incident_id"],
            thread_id,
            proposal_record(state["incident_id"], result.remediation),
        )
    return {
        "hypotheses": result.hypotheses,
        "actions": [action],
        **outcome_fields(
            result, state["unreachable_sources"], registry, causes_acted_on(state["evidence"])
        ),
    }


def name_the_failed_job(result: RcaOutput, evidence: Sequence[Evidence]) -> RcaOutput:
    """Relabel a dependency fault that is over as the job failure it left behind.

    `dependency_timeout` means a dependency that is slow or failing now. When every dependency
    read back healthy, no dependency fault was acted on earlier in the run, and the proposed fix
    is a rerun of a job, the dependency has recovered and the fault left to fix is the job that
    failed while it was down: `ingestion_job_failure`. The two hypotheses swap scores, so the
    label stays the highest-scored name. Decided here in code, so the prompt is unchanged.
    """
    if result.root_cause is None or result.remediation is None:
        return result
    if result.root_cause.label != "dependency_timeout":
        return result
    if result.remediation.action != "rerun_partition":
        return result
    statuses = [item.payload.get("status") for item in evidence if item.kind == "dependency"]
    if not statuses or any(status != "healthy" for status in statuses):
        return result
    if "dependency_timeout" in causes_acted_on(evidence):
        return result
    top = max(item.score for item in result.hypotheses)
    job = next((h for h in result.hypotheses if h.name == "ingestion_job_failure"), None)
    demoted = min(job.score if job is not None else 0.6, 0.6)
    hypotheses = [
        item.model_copy(update={"score": demoted})
        if item.name == "dependency_timeout"
        else item.model_copy(update={"score": top})
        if item.name == "ingestion_job_failure"
        else item
        for item in result.hypotheses
    ]
    if job is None:
        hypotheses.append(
            Hypothesis(
                name="ingestion_job_failure",
                score=top,
                supporting_evidence=list(result.root_cause.evidence_ids),
            )
        )
    return result.model_copy(
        update={
            "hypotheses": hypotheses,
            "root_cause": result.root_cause.model_copy(update={"label": "ingestion_job_failure"}),
        }
    )


def outcome_fields(
    result: RcaOutput,
    unreachable_sources: Sequence[str],
    registry: Registry,
    acted_on: Sequence[str] = (),
) -> dict[str, Any]:
    """The cause, remediation, status and escalation reason rca writes for `result`. `acted_on`
    holds the causes an applied action was already proposed for."""
    stop_reason = reason_to_stop_after_rca(
        result.hypotheses, result.root_cause is not None, unreachable_sources
    )
    if stop_reason is not None:
        return {
            "root_cause": None,
            "remediation": None,
            "status": "investigating",
            # Written here so escalate need not guess later from a budget that may also be spent.
            "escalation_reason": stop_reason,
        }
    if result.remediation is None:
        # A clear cause no runbook action fixes: a person gets the incident, with the cause. A
        # cause whose fix is already in effect is not that: its fix is done and the symptoms
        # persist, so the hand-off says so.
        handled = result.root_cause is not None and result.root_cause.label in acted_on
        return {
            "root_cause": result.root_cause,
            "remediation": None,
            "status": "investigating",
            "escalation_reason": "symptoms_persist" if handled else "no_runbook_action",
        }
    if not is_allowed(result.remediation, registry):
        return {
            "root_cause": result.root_cause,
            "remediation": result.remediation,
            "status": "investigating",
            "escalation_reason": "action_not_allowed",
        }
    return {
        "root_cause": result.root_cause,
        "remediation": result.remediation,
        "status": "awaiting_approval",
    }


def is_allowed(remediation: Remediation | None, registry: Registry) -> bool:
    """True when the remediation names a runbook action and its target and parameters fit it.
    Checked here as well as at execute, so an operator is never asked to approve a proposal
    execute would refuse."""
    if remediation is None or not registry.has(remediation.action):
        return False
    try:
        registry.validate_params(remediation.action, remediation.params, remediation.target)
    except ParameterError:
        return False
    return True


def proposal_record(incident_id: str, remediation: Remediation) -> dict[str, Any]:
    return {
        "event": "proposal",
        "idempotency_key": idempotency_key(incident_id, remediation),
        "action": remediation.action,
        "target": remediation.target,
        "params": dict(remediation.params),
        "evidence_ids": list(remediation.evidence_ids),
        "risk": remediation.risk,
    }


def check_citations(output: RcaOutput, evidence: list[Evidence]) -> None:
    """Raise `CitationError` unless every id the output cites exists in `evidence`."""
    for hypothesis in output.hypotheses:
        cited = [*hypothesis.supporting_evidence, *hypothesis.contradicting_evidence]
        # A hypothesis may cite nothing; anything it does cite must exist.
        if cited:
            assert_cited(cited, evidence)
    if output.root_cause is not None:
        assert_cited(output.root_cause.evidence_ids, evidence)
        assert_cites_observed(output.root_cause.evidence_ids, evidence)
    if output.remediation is not None:
        assert_cited(output.remediation.evidence_ids, evidence)
        assert_cites_observed(output.remediation.evidence_ids, evidence)


def check_consistent_with_triage(output: RcaOutput, state: IncidentState) -> None:
    """Raise `RcaConsistencyError` unless the re-scored names keep every triage name once, any
    added name is a catalogue label citing supporting evidence, and the root cause label is a
    highest-scored name. Added names are allowed because triage sees the symptoms alone and may
    never have listed the real cause."""
    triage_names = {item.name for item in state["hypotheses"]}
    names = [item.name for item in output.hypotheses]
    repeated = sorted({name for name in names if names.count(name) > 1})
    if repeated:
        raise RcaConsistencyError(
            f"The re-scored hypotheses must list each name exactly once. Repeated: {repeated}."
        )
    dropped = sorted(triage_names - set(names))
    added = [item for item in output.hypotheses if item.name not in triage_names]
    invented = sorted(item.name for item in added if item.name not in CAUSE_LABELS)
    if dropped or invented:
        raise RcaConsistencyError(
            "The re-scored hypotheses must keep the triage names and add only catalogue labels. "
            f"Dropped: {dropped}. Added outside the catalogue: {invented}."
        )
    label = output.root_cause.label if output.root_cause is not None else None
    uncited = sorted(item.name for item in added if not cites_its_evidence(item, label))
    if uncited:
        raise RcaConsistencyError(
            f"An added hypothesis must cite the evidence that supports it. Uncited: {uncited}."
        )
    if output.root_cause is None:
        return
    top_score = max(item.score for item in output.hypotheses)
    top_names = {item.name for item in output.hypotheses if item.score == top_score}
    if output.root_cause.label not in top_names:
        raise RcaConsistencyError(
            f"The root cause label '{output.root_cause.label}' is not the highest-scored "
            f"hypothesis ({sorted(top_names)})."
        )


def cites_its_evidence(added: Hypothesis, root_cause_label: str | None) -> bool:
    """True when a hypothesis triage never listed is grounded in evidence: it cites what
    supports it, or, when it is not the named root cause, what rules it out. A cause the model
    raises only to dismiss (a deploy that came after the failure) has nothing supporting it to
    cite, and in sealed set 7 rejecting it sent a correctly diagnosed incident to a person."""
    if added.supporting_evidence:
        return True
    return added.name != root_cause_label and bool(added.contradicting_evidence)


def is_ambiguous(output: RcaOutput) -> bool:
    """True when the two highest re-scored scores differ by less than `AMBIGUITY_MARGIN`."""
    return has_ambiguous_scores(output.hypotheses)


def has_ambiguous_scores(hypotheses: Sequence[Hypothesis]) -> bool:
    """The margin rule over any hypotheses; a single hypothesis is never ambiguous."""
    if len(hypotheses) < 2:
        return False
    best, runner_up = sorted((item.score for item in hypotheses), reverse=True)[:2]
    # Rounded so 0.65 against 0.50 sits exactly on the margin instead of a float error beyond it.
    return round(best - runner_up, 9) < AMBIGUITY_MARGIN


def awaits_an_unreachable_source(
    hypotheses: Sequence[Hypothesis], unreachable_sources: Sequence[str]
) -> bool:
    """True when a hypothesis is still open and every source that could settle it is
    unreachable, so the evidence cannot rule it out."""
    return any(
        item.score >= OPEN_HYPOTHESIS_MIN_SCORE
        and all(source in unreachable_sources for source in deciding_sources(item.name))
        for item in hypotheses
    )


def reason_to_stop_after_rca(
    hypotheses: Sequence[Hypothesis], has_root_cause: bool, unreachable_sources: Sequence[str]
) -> EscalationReason | None:
    """Why rca's result must go to a human instead of approval, or None when it may proceed.
    A source outage is named first, because it tells the human what to fix before re-running."""
    if awaits_an_unreachable_source(hypotheses, unreachable_sources):
        return "source_outage"
    if not has_root_cause or has_ambiguous_scores(hypotheses):
        return "ambiguous"
    return None


def after_rca(state: IncidentState) -> str:
    """The edge after rca: `escalate` when there is a reason to stop, else `approval`."""
    if state["escalation_reason"] is not None:
        return "escalate"
    stop_reason = reason_to_stop_after_rca(
        state["hypotheses"], state["root_cause"] is not None, state["unreachable_sources"]
    )
    return "approval" if stop_reason is None else "escalate"


def rca_human_prompt(state: IncidentState, nonce: str, registry: Registry | None = None) -> str:
    """The service, symptoms, hypotheses, the runbook's actions when `registry` is given, any
    unreachable sources and applied actions, then the fenced evidence."""
    symptoms = "\n".join(f"- {neutralise_delimiters(symptom)}" for symptom in state["symptoms"])
    triage_names = ", ".join(neutralise_delimiters(item.name) for item in state["hypotheses"])
    lines = [
        f"Service: {neutralise_delimiters(state['service'])}",
        f"Symptoms:\n{symptoms}",
        f"Hypotheses to re-score: {triage_names}",
    ]
    if registry is not None:
        # Without it a model proposes actions the runbook does not declare.
        lines.append(describe_actions(registry))
    if state["unreachable_sources"]:
        lines.append(f"Unreachable sources: {', '.join(state['unreachable_sources'])}")
    applied = applied_action_names(state["evidence"])
    if applied:
        lines.append(f"Actions already applied: {', '.join(applied)}")
    acted_on = causes_acted_on(state["evidence"])
    if acted_on:
        lines.append(f"Causes already acted on: {', '.join(acted_on)}")
    possibly_applied = possibly_applied_action_names(state["evidence"])
    if possibly_applied:
        lines.append(f"Actions possibly applied: {', '.join(possibly_applied)}")
    return "\n".join(lines) + "\n\n" + render_evidence(state["evidence"], nonce)


def applied_action_names(evidence: Sequence[Evidence]) -> list[str]:
    """The distinct names of actions recorded as in effect, in the order applied."""
    names = [
        action_name(item)
        for item in evidence
        if item.kind == "action" and item.payload.get("applied") is True
    ]
    return list(dict.fromkeys(names))


def causes_acted_on(evidence: Sequence[Evidence]) -> list[str]:
    """The causes that applied actions were proposed for, in the order applied. The label was
    validated against the catalogue when the root cause was written."""
    causes = [
        str(neutralise_delimiters(str(item.payload["for_cause"])))
        for item in evidence
        if item.kind == "action"
        and item.payload.get("applied") is True
        and isinstance(item.payload.get("for_cause"), str)
    ]
    return list(dict.fromkeys(causes))


def possibly_applied_action_names(evidence: Sequence[Evidence]) -> list[str]:
    """Names of actions whose apply raised and that no evidence records as applied: rca must not
    assume either way."""
    applied = set(applied_action_names(evidence))
    names = [
        action_name(item)
        for item in evidence
        if item.kind == "action" and item.payload.get("effect") == "unknown"
    ]
    return [name for name in dict.fromkeys(names) if name not in applied]


def action_name(item: Evidence) -> str:
    return str(neutralise_delimiters(str(item.payload.get("action", item.id))))


def render_evidence(evidence: Sequence[Evidence], nonce: str) -> str:
    """The evidence block: one JSON line per item between the markers fenced with `nonce`."""
    opening, closing = fence_markers(nonce)
    lines = [
        json.dumps({"id": item.id, "kind": item.kind, "payload": item.payload}, ensure_ascii=False)
        for item in evidence
    ]
    return "\n".join([opening, *lines, closing])
