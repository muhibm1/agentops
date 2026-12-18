"""The verify node: re-reads the source after an action and decides, by a rule written in code,
whether the symptoms are cleared (ADR 0003).

Cleared means at least one signal arrived after the incident opened, every catalogue metric
observed since then has its latest value inside the healthy range below, every series of the
service's own that clearly moved during the incident is back near where it started, every series of
the service's own that held steady during the incident still holds steady, no log line since then
is at level ERROR, and both the metric and the log read succeeded. No model takes part in the
decision.
"""

import itertools
from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import Any

from langchain_core.runnables import RunnableConfig
from langgraph.types import Send
from pydantic import BaseModel, ConfigDict

from agentops.actions.audit import AuditLog
from agentops.actions.registry import Registry
from agentops.nodes import run_thread_id
from agentops.nodes.evidence import METRIC_CATALOGUE, as_evidence, read_with_one_retry
from agentops.nodes.router import route_to_sources
from agentops.sources.base import VERIFY_WINDOW, EvidenceSource, LogLine, Series, Window
from agentops.state import Action, Evidence, IncidentState

# Healthy ranges for every metric in METRIC_CATALOGUE (src/agentops/nodes/evidence.py). A new
# catalogue metric needs a range here in the same change.
HEALTHY_MAXIMUM: dict[str, float] = {
    "error_rate": 0.01,
    "p99_latency_ms": 500,
    "db_pool_utilisation": 0.85,
    "disk_io_utilisation": 0.85,
    "memory_utilisation": 0.85,
    "dependency_p99_ms": 1000,
    "ingestion_lag_seconds": 3600,
}
HEALTHY_MINIMUM: dict[str, float] = {"rows_written": 1}
# A metric outside its declared range still counts as recovered when it is back within 10% of its
# own level from before the incident, provided it clearly moved during the incident (its worst
# reading is 1.5 times worse than that level). A service whose normal p99 is 900 ms is healthy at
# 900 ms; a metric that was bad all along never counts as recovered.
RECOVERY_TOLERANCE = 0.10
MOVED_FACTOR = 1.5
# A service's own series (named by the source's listing, not the catalogue) has no declared range.
# It is judged only when it clearly moved during the incident: its reading farthest from its first
# one is at least MOVED_FACTOR times that first reading, or away from a first reading of zero. It
# has recovered when it is back within this share of that excursion from its first reading, so an
# error rate that went from 0.3% to 43% must come back under about 4.6%.
EXCURSION_RECOVERY_SHARE = 0.10
# A series not yet back within that share still counts as recovering when every reading from its
# farthest one on moves back toward its first reading (at least two such steps, none flat or
# backwards) and the latest has covered this share of the excursion: a cache refilling after a
# failover (hit ratio 0.04, 0.21, 0.40, 0.70 against 0.97 before) is mending on its own, while a
# series that stalls or turns back is not.
STILL_RECOVERING_SHARE = 2 / 3
STILL_RECOVERING_STEPS = 2
# A service's own series that held steady during the incident is read after the action too, and
# fails verify when its latest reading leaves the band its readings before the opening kept to by
# MOVED_FACTOR or more (or leaves zero, for a series that was zero throughout). An action can fix
# the paged symptom and break something the incident never touched: in sealed set 6 a rerun
# filled an empty route list, but with every stop plotted outside the service area, a ratio that
# had sat at 0 all morning.
ERROR_LEVEL = "ERROR"
# Every level that counts as an error line, compared after stripping and upper-casing. A real
# adapter may say FATAL or CRITICAL where the scenarios say ERROR; none of them is health.
ERROR_LEVELS = frozenset(
    {
        ERROR_LEVEL,
        "ERR",
        "FATAL",
        "CRITICAL",
        "CRIT",
        "ALERT",
        "EMERG",
        "EMERGENCY",
        "PANIC",
        "SEVERE",
    }
)
# Verify's reads are recorded under their own tool names, so they never spend the
# investigation budget that merge charges for evidence reads.
METRICS_TOOL = "verify_get_metrics"
LOGS_TOOL = "verify_get_logs"


class VerifyResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    cleared: bool
    unhealthy_metrics: list[str]
    error_lines: list[str]
    # Sources ("metrics", "logs") whose post-action read failed on every attempt.
    unreadable_sources: list[str]


def verify(
    state: IncidentState,
    config: RunnableConfig,
    *,
    source: EvidenceSource,
    audit: AuditLog,
    registry: Registry,
) -> dict[str, Any]:
    """Read the post-action signals over the executed action's verify window, judge them, audit
    the verdict and write the next step.

    Raises ValueError when the run's `configurable` has no thread id.
    """
    thread_id = run_thread_id(config, "verify")
    round_number = verify_rounds(state) + 1
    excursions = own_series_excursions(state)
    trends = own_series_trends(state, excursions)
    steady = own_series_steady_bands(state, excursions)
    series, lines, actions = read_post_action_signals(
        state, source, verify_window(state, registry), sorted({*excursions, *steady})
    )
    result = judge(
        unjudged_series(state, series),
        unjudged_lines(state, lines),
        unreadable_sources(actions),
        pre_incident_levels(state),
        excursions,
        trends,
        steady,
    )
    execution = state["execution"]
    audit.append(
        state["incident_id"],
        thread_id,
        {
            "event": "verify",
            "idempotency_key": execution.idempotency_key if execution else None,
            "round": round_number,
            **result.model_dump(),
        },
    )
    evidence = verify_evidence(round_number, series, lines)
    return {"evidence": evidence, "actions": actions, **next_step_fields(state, result.cleared)}


def after_verify(state: IncidentState) -> list[Send] | str:
    """The edge after verify: `escalate` when verify wrote a reason, `postmortem` when the
    symptoms cleared (verify leaves the status at `verifying`), otherwise back to the router."""
    if state["escalation_reason"] is not None:
        return "escalate"
    if state["status"] == "verifying":
        return "postmortem"
    return route_to_sources(state)


def judge(
    series: list[Series],
    lines: list[LogLine],
    unreadable: list[str] | None = None,
    levels: dict[str, float] | None = None,
    excursions: dict[str, tuple[float, float]] | None = None,
    trends: dict[str, list[float]] | None = None,
    steady: dict[str, tuple[float, float]] | None = None,
) -> VerifyResult:
    """ADR 0003's rule over signals already limited to after the incident opened. A source that
    could not be read is never "cleared": silence from a dead backend is not health. `levels`
    holds each metric's own healthy level from before the incident, where one is known;
    `excursions` holds, for each of the service's own series that moved during the incident,
    its first reading and its reading farthest from it; `trends` holds, for those series, the
    investigation's readings from the farthest one on, in time order; `steady` holds, for the
    service's own series that held steady during the incident, the lowest and highest reading
    before the opening."""
    unreadable = unreadable or []
    levels = levels or {}
    excursions = excursions or {}
    trends = trends or {}
    steady = steady or {}
    unhealthy = sorted(
        item.name for item in series if not series_healthy(item, levels, excursions, trends, steady)
    )
    error_lines = [line.id for line in lines if line.level.strip().upper() in ERROR_LEVELS]
    has_signal = any(item.points for item in series) or bool(lines)
    return VerifyResult(
        cleared=has_signal and not unhealthy and not error_lines and not unreadable,
        unhealthy_metrics=unhealthy,
        error_lines=error_lines,
        unreadable_sources=unreadable,
    )


def series_healthy(
    item: Series,
    levels: dict[str, float],
    excursions: dict[str, tuple[float, float]],
    trends: dict[str, list[float]],
    steady: dict[str, tuple[float, float]],
) -> bool:
    """One post-action series against the rule for its kind: a ranged metric against its range,
    an own series that moved against its excursion, an own series that held steady against its
    band."""
    ranged = item.name in HEALTHY_MAXIMUM or item.name in HEALTHY_MINIMUM
    if not ranged and item.name in excursions:
        return own_series_recovered(item, excursions[item.name], trends.get(item.name, []))
    if not ranged and item.name in steady:
        return holds_steady(latest_value(item), steady[item.name])
    return is_healthy(item.name, latest_value(item), levels.get(item.name))


def holds_steady(value: float, band: tuple[float, float]) -> bool:
    """True when `value` stays within `MOVED_FACTOR` of the band a series kept to before the
    incident opened: a series that was zero throughout must still be zero."""
    low, high = band
    if low == high == 0:
        return value == 0
    floor = low / MOVED_FACTOR if low > 0 else low * MOVED_FACTOR
    ceiling = high * MOVED_FACTOR if high > 0 else high / MOVED_FACTOR
    return floor <= value <= ceiling


def unjudged_lines(state: IncidentState, lines: list[LogLine]) -> list[LogLine]:
    """The lines an earlier verify round has not already read. A line verify judged before the
    latest action was logged before that action took effect, so it says nothing about whether
    the latest action worked; a fault that is still there logs new lines."""
    already_read = {
        item.id.split("-", 2)[2]
        for item in state["evidence"]
        if item.kind == "log" and item.id.startswith("verify-")
    }
    return [line for line in lines if line.id not in already_read]


def unjudged_series(state: IncidentState, series: list[Series]) -> list[Series]:
    """Each series cut down to the readings an earlier verify round has not already read; a
    series with none left is dropped. Like a log line, a reading verify judged before the latest
    action was taken before that action took effect and says nothing about whether it worked.
    In sealed set 7 a slow address lookup, read once after a first fix, was read again unchanged
    after the circuit to it was opened, and that old reading sent a cleared incident to a
    person."""
    already_read: dict[str, set[datetime]] = {}
    for item in state["evidence"]:
        name = item.payload.get("name")
        if item.kind != "metric" or not item.id.startswith("verify-") or not isinstance(name, str):
            continue
        for point in item.payload.get("points", []):
            already_read.setdefault(name, set()).add(datetime.fromisoformat(point["at"]))
    fresh = [
        item.model_copy(
            update={
                "points": [p for p in item.points if p.at not in already_read.get(item.name, ())]
            }
        )
        for item in series
    ]
    return [item for item in fresh if item.points]


def unreadable_sources(actions: list[Action]) -> list[str]:
    """Which of metrics and logs have read attempts in `actions`, none of which succeeded."""
    unreadable = []
    for name, tool in (("logs", LOGS_TOOL), ("metrics", METRICS_TOOL)):
        attempts = [action for action in actions if action.tool == tool]
        if not any(action.ok for action in attempts):
            unreadable.append(name)
    return unreadable


def is_healthy(metric: str, value: float, level: float | None = None) -> bool:
    """Within the declared range, or back within `RECOVERY_TOLERANCE` of the metric's own level
    from before the incident when that level is known."""
    if metric in HEALTHY_MAXIMUM:
        if value <= HEALTHY_MAXIMUM[metric]:
            return True
        return level is not None and value <= level * (1 + RECOVERY_TOLERANCE)
    if metric in HEALTHY_MINIMUM:
        if value >= HEALTHY_MINIMUM[metric]:
            return True
        return level is not None and value >= level * (1 - RECOVERY_TOLERANCE)
    # A metric with no declared range cannot be judged, and "cannot judge" is not "healthy".
    return False


def pre_incident_levels(state: IncidentState) -> dict[str, float]:
    """Each ranged metric's own healthy level, read from the investigation's evidence: its best
    reading up to the incident's opening, kept only when its worst reading in that span is at
    least `MOVED_FACTOR` times worse, so the metric demonstrably broke during the incident.
    Verify's own readings (ids `verify-...`) are after the opening and never count."""
    levels: dict[str, float] = {}
    for item in state["evidence"]:
        if item.kind != "metric" or item.id.startswith("verify-"):
            continue
        name = item.payload.get("name")
        values = [
            float(point["value"])
            for point in item.payload.get("points", [])
            if datetime.fromisoformat(point["at"]) <= state["opened_at"]
        ]
        if not isinstance(name, str) or len(values) < 2:
            continue
        if name in HEALTHY_MAXIMUM:
            best, worst = min(values), max(values)
            if best > 0 and worst >= best * MOVED_FACTOR:
                levels[name] = best
        elif name in HEALTHY_MINIMUM:
            best, worst = max(values), min(values)
            if best > 0 and worst * MOVED_FACTOR <= best:
                levels[name] = best
    return levels


def own_series_excursions(state: IncidentState) -> dict[str, tuple[float, float]]:
    """For each series the investigation read that has no declared range, its first reading up
    to the incident's opening and its reading farthest from that one, kept only when the series
    clearly moved (see `EXCURSION_RECOVERY_SHARE`). Verify's own readings never count."""
    points: dict[str, list[tuple[datetime, float]]] = {}
    for item in state["evidence"]:
        if item.kind != "metric" or item.id.startswith("verify-"):
            continue
        name = item.payload.get("name")
        if not isinstance(name, str) or name in HEALTHY_MAXIMUM or name in HEALTHY_MINIMUM:
            continue
        for point in item.payload.get("points", []):
            at = datetime.fromisoformat(point["at"])
            if at <= state["opened_at"]:
                points.setdefault(name, []).append((at, float(point["value"])))
    excursions: dict[str, tuple[float, float]] = {}
    for name, readings in points.items():
        if len(readings) < 2:
            continue
        values = [value for _, value in sorted(readings)]
        first = values[0]
        farthest = max(values, key=lambda value: abs(value - first))
        if moved(first, farthest) and not swung_back_past_start(values, first, farthest):
            excursions[name] = (first, farthest)
    return excursions


def swung_back_past_start(values: Sequence[float], first: float, farthest: float) -> bool:
    """True when, after its farthest reading, the series came back and went past its first
    reading on the other side by more than `EXCURSION_RECOVERY_SHARE` of the excursion. Such a
    series swings both ways around its start, so it has no single excursion to recover from and
    is judged against the band it kept to instead. In sealed set 7 a publish latency read 240,
    90, 220, 310 and 110 ms before the incident opened; treating the dip to 90 as a fault made
    a healthy 180 ms after the fix look unrecovered."""
    after = values[len(values) - 1 - list(reversed(values)).index(farthest) :]
    allowance = EXCURSION_RECOVERY_SHARE * abs(farthest - first)
    if farthest > first:
        return any(value < first - allowance for value in after)
    return any(value > first + allowance for value in after)


def own_series_steady_bands(
    state: IncidentState, excursions: dict[str, tuple[float, float]]
) -> dict[str, tuple[float, float]]:
    """For each series the investigation read that has no declared range and did not move (it is
    not in `excursions`), the lowest and highest of its readings up to the incident's opening.
    Verify's own readings never count."""
    points: dict[str, list[float]] = {}
    for item in state["evidence"]:
        name = item.payload.get("name")
        if (
            item.kind != "metric"
            or item.id.startswith("verify-")
            or not isinstance(name, str)
            or name in HEALTHY_MAXIMUM
            or name in HEALTHY_MINIMUM
            or name in excursions
        ):
            continue
        for point in item.payload.get("points", []):
            if datetime.fromisoformat(point["at"]) <= state["opened_at"]:
                points.setdefault(name, []).append(float(point["value"]))
    return {name: (min(values), max(values)) for name, values in points.items()}


def own_series_trends(
    state: IncidentState, excursions: dict[str, tuple[float, float]]
) -> dict[str, list[float]]:
    """For each series in `excursions`, the investigation's readings up to the incident's opening
    from its farthest reading on, in time order. Verify's own readings never count."""
    points: dict[str, dict[datetime, float]] = {}
    for item in state["evidence"]:
        name = item.payload.get("name")
        if item.kind != "metric" or item.id.startswith("verify-") or name not in excursions:
            continue
        for point in item.payload.get("points", []):
            at = datetime.fromisoformat(point["at"])
            if at <= state["opened_at"]:
                points.setdefault(name, {})[at] = float(point["value"])
    trends: dict[str, list[float]] = {}
    for name, readings in points.items():
        values = [readings[at] for at in sorted(readings)]
        farthest = excursions[name][1]
        starts = [index for index, value in enumerate(values) if value == farthest]
        if starts:
            trends[name] = values[starts[-1] :]
    return trends


def own_series_recovered(
    item: Series, excursion: tuple[float, float], trend: Sequence[float]
) -> bool:
    """Back within `EXCURSION_RECOVERY_SHARE` of the excursion, or still recovering steadily."""
    after = [point.value for point in sorted(item.points, key=lambda point: point.at)]
    return recovered_from_excursion(after[-1], excursion) or still_recovering(
        [*trend, *after], excursion
    )


def still_recovering(values: Sequence[float], excursion: tuple[float, float]) -> bool:
    """True when `values`, starting at the excursion's farthest reading, move back toward the
    first reading at every step, for at least `STILL_RECOVERING_STEPS` steps, and the last has
    covered `STILL_RECOVERING_SHARE` of the excursion (see the constant)."""
    first, farthest = excursion
    if len(values) < STILL_RECOVERING_STEPS + 1 or values[0] != farthest:
        return False
    toward = 1 if first > farthest else -1
    steady = all((later - earlier) * toward > 0 for earlier, later in itertools.pairwise(values))
    covered = (values[-1] - farthest) * toward / abs(first - farthest)
    return steady and covered >= STILL_RECOVERING_SHARE


def moved(first: float, farthest: float) -> bool:
    """True when `farthest` is at least `MOVED_FACTOR` times away from `first` in either
    direction, or away from a first reading of zero."""
    if first == 0:
        return farthest != 0
    ratio = farthest / first
    return ratio >= MOVED_FACTOR or 0 <= ratio <= 1 / MOVED_FACTOR


def recovered_from_excursion(value: float, excursion: tuple[float, float]) -> bool:
    """True when `value` is back within `EXCURSION_RECOVERY_SHARE` of the excursion from the
    series' first reading, judged only on the side the series broke toward: a value past the
    first reading in the other direction (sales back above where they started, latency below
    it) is recovered too."""
    first, farthest = excursion
    allowance = EXCURSION_RECOVERY_SHARE * abs(farthest - first)
    if farthest > first:
        return value <= first + allowance
    return value >= first - allowance


def latest_value(series: Series) -> float:
    return max(series.points, key=lambda point: point.at).value


def next_step_fields(state: IncidentState, cleared: bool) -> dict[str, Any]:
    """Cleared: keep `verifying` for the postmortem. Not cleared: investigate again while the
    last execution changed something and budget is left, otherwise hand off with the reason.
    An execution whose effect is unknown is never looped on: a human has to find out whether
    the change took before anything else is proposed."""
    if cleared:
        return {"status": "verifying"}
    execution = state["execution"]
    if execution is not None and execution.applied is None:
        return {"escalation_reason": "effect_unknown"}
    if execution is None or not execution.applied:
        return {"escalation_reason": "symptoms_persist"}
    if state["investigation_budget"] <= 0:
        return {"escalation_reason": "budget_exhausted"}
    return {
        "status": "investigating",
        "approval": None,
        "remediation": None,
        "root_cause": None,
        "loops": state["loops"] + 1,
    }


def verify_window(state: IncidentState, registry: Registry) -> timedelta:
    """The executed action's runbook window; the 30-minute default when there is no execution
    or its action has left the runbook, since neither can declare a longer one."""
    execution = state["execution"]
    if execution is None or not registry.has(execution.action):
        return VERIFY_WINDOW
    return timedelta(minutes=registry.get(execution.action).verify_window_minutes)


def read_post_action_signals(
    state: IncidentState,
    source: EvidenceSource,
    window_length: timedelta,
    own_series: Sequence[str] = (),
) -> tuple[list[Series], list[LogLine], list[Action]]:
    """Metrics (the catalogue plus `own_series`, the service's own series the investigation read)
    and logs from the incident's opening to `window_length` after, keeping only points
    and lines later than the opening. A series left with no point is dropped."""
    opened_at = state["opened_at"]
    window = Window(start=opened_at, end=opened_at + window_length)
    names = [*METRIC_CATALOGUE, *(name for name in own_series if name not in METRIC_CATALOGUE)]
    series, metric_actions = read_with_one_retry(
        METRICS_TOOL, lambda: source.get_metrics(state["service"], names, window)
    )
    lines, log_actions = read_with_one_retry(
        LOGS_TOOL, lambda: source.get_logs(state["service"], window, None)
    )
    later_series = [
        item.model_copy(update={"points": [p for p in item.points if p.at > opened_at]})
        for item in series
    ]
    return (
        [item for item in later_series if item.points],
        [line for line in lines if line.timestamp > opened_at],
        [*metric_actions, *log_actions],
    )


def verify_evidence(
    round_number: int, series: list[Series], lines: list[LogLine]
) -> list[Evidence]:
    """The post-action signals as evidence, each id prefixed `verify-<round>-`."""
    items = [
        *(as_evidence(item, METRICS_TOOL, "metric") for item in series),
        *(as_evidence(line, LOGS_TOOL, "log") for line in lines),
    ]
    return [item.model_copy(update={"id": f"verify-{round_number}-{item.id}"}) for item in items]


def verify_rounds(state: IncidentState) -> int:
    """How many times verify has run: each run makes one first-attempt metrics read."""
    return sum(
        1 for action in state["actions"] if action.tool == METRICS_TOOL and action.attempt == 1
    )
