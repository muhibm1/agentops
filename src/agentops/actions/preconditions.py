"""Runbook preconditions, checked against the evidence source before anything is applied.

Each check reads the source only. A source error becomes a failed result: a check that cannot see
the system must not let an action through, nor crash the run.
"""

import re
from datetime import timedelta

from pydantic import BaseModel, ConfigDict

from agentops.actions.runbook import (
    ActionEntry,
    ConfigTrue,
    DependencyNotHealthy,
    DeploymentWithinMinutes,
    MetricAbove,
    MetricBelow,
    Precondition,
    PreviousVersionAvailable,
    TargetNamedInLogs,
)
from agentops.sources.base import ConfigValue, Deployment, EvidenceSource, Window
from agentops.state import IncidentState, Remediation

# Metrics are read up to the end of the action's verify window, so a check made after an earlier
# action sees the post-action points.
METRIC_LOOKBACK = timedelta(minutes=60)
# Deployments are read a day back, so a deployment too old to roll back is still reported.
DEPLOYMENT_LOOKBACK = timedelta(hours=24)
# A job target must be named by the incident's own logs, not anything an action wrote afterwards.
# A day back: a nightly job that wrote nothing is often noticed hours after it ran (sealed set 4,
# December 2026, refused four correct reruns of jobs that ran 63 to 129 minutes before opening).
TARGET_LOG_LOOKBACK = timedelta(hours=24)

Observed = ConfigValue | None


class PreconditionResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    check: str
    passed: bool
    observed: Observed
    detail: str


def evaluate(
    entry: ActionEntry, remediation: Remediation, state: IncidentState, source: EvidenceSource
) -> list[PreconditionResult]:
    """Every precondition `entry` declares, in order, evaluated for `remediation`. Never raises."""
    lookahead = timedelta(minutes=entry.verify_window_minutes)
    return [
        guarded(precondition, remediation, state, source, lookahead)
        for precondition in entry.preconditions
    ]


def guarded(
    precondition: Precondition,
    remediation: Remediation,
    state: IncidentState,
    source: EvidenceSource,
    lookahead: timedelta,
) -> PreconditionResult:
    try:
        return check_one(precondition, remediation, state, source, lookahead)
    except Exception as error:  # any source error fails the check
        return PreconditionResult(
            check=precondition.check,
            passed=False,
            observed=None,
            detail=f"The source raised {type(error).__name__} while checking {precondition.check}.",
        )


def check_one(
    precondition: Precondition,
    remediation: Remediation,
    state: IncidentState,
    source: EvidenceSource,
    lookahead: timedelta,
) -> PreconditionResult:
    match precondition:
        case MetricAbove() | MetricBelow():
            return metric_threshold(precondition, state, source, lookahead)
        case DeploymentWithinMinutes():
            return deployment_within_minutes(precondition, remediation, state, source)
        case PreviousVersionAvailable():
            return previous_version_available(precondition, remediation, state, source)
        case DependencyNotHealthy():
            return dependency_not_healthy(precondition, remediation, state, source)
        case ConfigTrue():
            return config_true(precondition, state, source)
        case TargetNamedInLogs():
            return target_named_in_logs(precondition, remediation, state, source)


def metric_threshold(
    precondition: MetricAbove | MetricBelow,
    state: IncidentState,
    source: EvidenceSource,
    lookahead: timedelta,
) -> PreconditionResult:
    """The latest point of the metric in the window, compared strictly with the threshold."""
    window = Window(start=state["opened_at"] - METRIC_LOOKBACK, end=state["opened_at"] + lookahead)
    series = source.get_metrics(state["service"], [precondition.metric], window)
    points = [point for item in series if item.name == precondition.metric for point in item.points]
    if not points:
        return failed(precondition.check, None, f"{precondition.metric} has no points.")
    latest = max(points, key=lambda point: point.at).value
    is_above = isinstance(precondition, MetricAbove)
    passed = latest > precondition.value if is_above else latest < precondition.value
    relation = "above" if is_above else "below"
    verdict = "is" if passed else "is not"
    return PreconditionResult(
        check=precondition.check,
        passed=passed,
        observed=latest,
        detail=f"{precondition.metric} {verdict} {relation} {precondition.value:g} "
        f"(latest {latest:g}).",
    )


def deployment_within_minutes(
    precondition: DeploymentWithinMinutes,
    remediation: Remediation,
    state: IncidentState,
    source: EvidenceSource,
) -> PreconditionResult:
    target = rollback_target(precondition.check, remediation, state, source)
    if isinstance(target, PreconditionResult):
        return target
    age = state["opened_at"] - target.deployed_at
    minutes_ago = int(age.total_seconds() // 60)
    passed = minutes_ago <= precondition.minutes
    verdict = "within" if passed else "older than"
    return PreconditionResult(
        check=precondition.check,
        passed=passed,
        observed=minutes_ago,
        detail=f"Deployment {target.id} is {minutes_ago} minutes old, {verdict} the "
        f"{precondition.minutes} minute limit.",
    )


def previous_version_available(
    precondition: PreviousVersionAvailable,
    remediation: Remediation,
    state: IncidentState,
    source: EvidenceSource,
) -> PreconditionResult:
    """A previous version exists and, when `to_version` is given, it is that version."""
    target = rollback_target(precondition.check, remediation, state, source)
    if isinstance(target, PreconditionResult):
        return target
    if not target.previous_version:
        return failed(precondition.check, None, "No previous version is recorded.")
    wanted = remediation.params.get("to_version")
    passed = wanted is None or wanted == target.previous_version
    detail = (
        f"Previous version {target.previous_version} is available."
        if passed
        else f"The requested version is not the previous version {target.previous_version}."
    )
    return PreconditionResult(
        check=precondition.check, passed=passed, observed=target.previous_version, detail=detail
    )


def dependency_not_healthy(
    precondition: DependencyNotHealthy,
    remediation: Remediation,
    state: IncidentState,
    source: EvidenceSource,
) -> PreconditionResult:
    statuses = source.get_dependency_health(state["service"])
    status = next((item.status for item in statuses if item.name == remediation.target), None)
    if status is None:
        return failed(precondition.check, None, f"No dependency named {remediation.target}.")
    passed = status != "healthy"
    return PreconditionResult(
        check=precondition.check,
        passed=passed,
        observed=status,
        detail=f"Dependency {remediation.target} is {status}.",
    )


def config_true(
    precondition: ConfigTrue, state: IncidentState, source: EvidenceSource
) -> PreconditionResult:
    config = source.get_config(state["service"])
    if precondition.key not in config:
        return failed(precondition.check, None, f"Config has no key {precondition.key}.")
    value = config[precondition.key]
    passed = value is True
    verdict = "is" if passed else "is not"
    return PreconditionResult(
        check=precondition.check,
        passed=passed,
        observed=value,
        detail=f"Config {precondition.key} {verdict} true.",
    )


def target_named_in_logs(
    precondition: TargetNamedInLogs,
    remediation: Remediation,
    state: IncidentState,
    source: EvidenceSource,
) -> PreconditionResult:
    """Passes when a log line from the day before the incident opened names the target as a
    whole, casefolded token; observes that line's id. A letter, digit, `_` or `-` next to the
    target means a longer name (`reindex-job` inside `reindex-job-nightly`), which does not count.

    This ties the target to the observed logs, not to the operator's intent: a target named only
    in an injected line passes too, and the dry run the operator reads is the control for that."""
    opened_at = state["opened_at"]
    window = Window(start=opened_at - TARGET_LOG_LOOKBACK, end=opened_at)
    whole_token = re.compile(rf"(?<![\w-]){re.escape(remediation.target.casefold())}(?![\w-])")
    lines = source.get_logs(state["service"], window, None)
    naming = next((line for line in lines if whole_token.search(line.message.casefold())), None)
    if naming is None:
        return failed(
            precondition.check,
            None,
            f"No log line in the day before the incident opened names {remediation.target}.",
        )
    return PreconditionResult(
        check=precondition.check,
        passed=True,
        observed=naming.id,
        detail=f"Log line {naming.id} names {remediation.target}.",
    )


def rollback_target(
    check: str, remediation: Remediation, state: IncidentState, source: EvidenceSource
) -> Deployment | PreconditionResult:
    """The deployment a rollback targets, or the failed result that says why it cannot be.

    The target need not be the latest deployment: a later deployment of another component
    (a footer change after the faulty worker release) does not undo the fault. It must not have
    been built on, though: a later deployment whose previous version is the target's version
    shipped on top of it, and rolling the target back would silently undo that one too."""
    window = Window(start=state["opened_at"] - DEPLOYMENT_LOOKBACK, end=state["opened_at"])
    deployments = source.get_deployments(state["service"], window)
    target = next((item for item in deployments if item.id == remediation.target), None)
    if target is None:
        return failed(check, None, f"No deployment {remediation.target} in the last 24 hours.")
    on_top = next(
        (
            item
            for item in sorted(deployments, key=lambda item: item.deployed_at)
            if item.deployed_at > target.deployed_at and item.previous_version == target.version
        ),
        None,
    )
    if on_top is not None:
        return failed(
            check,
            on_top.id,
            f"Deployment {on_top.id} shipped on top of {target.id}, so rolling {target.id} back "
            f"would undo it too.",
        )
    return target


def failed(check: str, observed: Observed, detail: str) -> PreconditionResult:
    return PreconditionResult(check=check, passed=False, observed=observed, detail=detail)
