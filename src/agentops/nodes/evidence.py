"""The three evidence nodes: `logs`, `metrics` and `deploys`, each reading one kind of source.

They run in one super-step and append through the `evidence` and `actions` reducers. A read that
fails is retried once inside the node and both attempts are recorded; a source that fails twice
yields no evidence and never fails the run (increment-2 ADR 0001).

Every payload string has the prompt delimiters `<<<` and `>>>` broken up before it enters
state, so a log line cannot open or close the untrusted-evidence block the rca prompt builds.
"""

import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any, Literal, Protocol, TypeVar, runtime_checkable

from pydantic import BaseModel

from agentops.nodes import neutralise_delimiters
from agentops.sources.base import (
    ConfigValue,
    Deployment,
    EvidenceSource,
    LogLine,
    Series,
    Window,
)
from agentops.state import Action, Evidence, EvidenceKind, IncidentState

SourceName = Literal["logs", "metrics", "deploys"]
# Logs and metrics: three hours before the incident opened, times (loops + 1). A slow-burn fault
# often starts an hour or two before anyone is paged.
EVIDENCE_WINDOW = timedelta(hours=3)
# The logs read also looks back a week before that window, for the change behind a slow fault: a
# feed format switched days ago, an index that has grown since a load three nights back, a nightly
# export that failed five hours before anyone was paged (sealed set 4, December 2026). Only the
# newest lines of that history are kept, so a busy week cannot flood rca; on a real service with
# heavy logging this history wants a change-event filter, not just a cap.
LOG_HISTORY = timedelta(days=7)
MAX_LOG_HISTORY_LINES = 40
# The metrics read reaches back the same week, for the series a nightly or daily job writes once
# per run: a share of records with an unknown language, written at 01:20 and paged on at 09:30,
# has no point in a three-hour window (sealed set 5, December 2026). Each series keeps every point
# in the window and its newest few points before it, enough for the last runs and a baseline.
METRIC_HISTORY = LOG_HISTORY
MAX_METRIC_HISTORY_POINTS = 6
# Deploys are few and a regression can surface hours after one, so a whole day is read.
DEPLOY_LOOKBACK = timedelta(hours=24)
READ_ATTEMPTS = 2
# The most metric series one read takes in, so a service publishing thousands cannot flood rca.
MAX_METRIC_SERIES = 24
CONFIG_EVIDENCE_ID = "config-snapshot"
# A regression's first errors come minutes after its deploy, which can be older than the logs
# window. The deploys node reads the logs from the oldest such deploy up to that window once per
# run, keeping at most this many lines (the earliest), so a noisy day cannot flood rca.
LOGS_AFTER_DEPLOY_TOOL = "get_logs_after_deploy"
MAX_LOG_LINES_AFTER_DEPLOY = 20
# Always read: the generic series every service is expected to publish. A source that can list
# the service's own series names adds those too (`ListsMetrics`).
METRIC_CATALOGUE = [
    "error_rate",
    "p99_latency_ms",
    "db_pool_utilisation",
    "dependency_p99_ms",
    "rows_written",
    "ingestion_lag_seconds",
    "disk_io_utilisation",
    "memory_utilisation",
]
# The source reads each node makes, first read first. Merge charges one budget unit per attempt
# at any of these tools, and the router treats the first as "this source was asked".
SOURCE_READ_TOOLS: dict[SourceName, tuple[str, ...]] = {
    "logs": ("get_logs",),
    "metrics": ("get_metrics", "get_dependency_health"),
    "deploys": ("get_deployments", "get_config", LOGS_AFTER_DEPLOY_TOOL),
}
ALL_SOURCE_READ_TOOLS = frozenset(tool for tools in SOURCE_READ_TOOLS.values() for tool in tools)

SourceItem = TypeVar("SourceItem", bound=BaseModel)


def logs(state: IncidentState, *, source: EvidenceSource) -> dict[str, Any]:
    """Read the service's log lines for the current window and the week before it, keeping every
    line in the window and the newest `MAX_LOG_HISTORY_LINES` of the history."""
    window = window_for(state)
    reach = Window(start=min(window.start, state["opened_at"] - LOG_HISTORY), end=window.end)
    items, actions = read_with_one_retry(
        "get_logs", lambda: source.get_logs(state["service"], reach, None)
    )
    return {
        "evidence": as_evidence_list(with_history(items, window), "get_logs", "log"),
        "actions": actions,
    }


def with_history(lines: list[LogLine], window: Window) -> list[LogLine]:
    """Every line inside `window`, after the newest `MAX_LOG_HISTORY_LINES` lines before it, in
    time order."""
    recent = [line for line in lines if line.timestamp >= window.start]
    older = sorted(
        (line for line in lines if line.timestamp < window.start), key=lambda line: line.timestamp
    )
    kept = older[-MAX_LOG_HISTORY_LINES:] if MAX_LOG_HISTORY_LINES else []
    return [*kept, *sorted(recent, key=lambda line: line.timestamp)]


def metrics(state: IncidentState, *, source: EvidenceSource) -> dict[str, Any]:
    """Read the catalogue and the service's own series for the current window and the week before
    it, then the dependency health."""
    window = window_for(state)
    reach = Window(start=min(window.start, state["opened_at"] - METRIC_HISTORY), end=window.end)
    series, series_actions = read_with_one_retry(
        "get_metrics",
        lambda: source.get_metrics(state["service"], metric_names(source, state["service"]), reach),
    )
    series = [trimmed for item in series if (trimmed := series_with_history(item, window))]
    dependencies, dependency_actions = read_with_one_retry(
        "get_dependency_health", lambda: source.get_dependency_health(state["service"])
    )
    return {
        "evidence": [
            *as_evidence_list(series, "get_metrics", "metric"),
            *as_evidence_list(dependencies, "get_dependency_health", "dependency"),
        ],
        "actions": [*series_actions, *dependency_actions],
    }


def series_with_history(series: Series, window: Window) -> Series | None:
    """`series` with every point inside `window` and its newest `MAX_METRIC_HISTORY_POINTS`
    points before it, in time order; None when nothing is left."""
    points = sorted(series.points, key=lambda point: point.at)
    older = [point for point in points if point.at < window.start]
    recent = [point for point in points if point.at >= window.start]
    kept = [*older[-MAX_METRIC_HISTORY_POINTS:], *recent] if MAX_METRIC_HISTORY_POINTS else recent
    return series.model_copy(update={"points": kept}) if kept else None


def deploys(state: IncidentState, *, source: EvidenceSource) -> dict[str, Any]:
    """Read the service's changes: its deployments over the last day, then, in the first round
    only, its current config and the logs that follow any deploy older than the logs window."""
    lookback = Window(start=state["opened_at"] - DEPLOY_LOOKBACK, end=state["opened_at"])
    items, actions = read_with_one_retry(
        "get_deployments", lambda: source.get_deployments(state["service"], lookback)
    )
    configs: list[ConfigSnapshot] = []
    later_actions: list[Action] = []
    lines: list[LogLine] = []
    if not config_was_read(state):  # current state: a later round would read the same values
        configs, later_actions = read_with_one_retry(
            "get_config", lambda: [ConfigSnapshot(values=source.get_config(state["service"]))]
        )
        lines, gap_actions = logs_after_older_deploys(state, source, items)
        later_actions += gap_actions
    return {
        "evidence": [
            *as_evidence_list(items, "get_deployments", "deployment"),
            *[as_evidence(item, "get_config", "config") for item in configs if item.values],
            *as_evidence_list(lines, LOGS_AFTER_DEPLOY_TOOL, "log"),
        ],
        "actions": [*actions, *later_actions],
    }


def logs_after_older_deploys(
    state: IncidentState, source: EvidenceSource, deployments: list[Deployment]
) -> tuple[list[LogLine], list[Action]]:
    """The earliest log lines from the oldest deploy before the logs window up to that window;
    nothing, and no read, when every deploy falls inside the window."""
    window_start = window_for(state).start
    older = [item.deployed_at for item in deployments if item.deployed_at < window_start]
    if not older:
        return [], []
    gap = Window(start=min(older), end=window_start)
    lines, actions = read_with_one_retry(
        LOGS_AFTER_DEPLOY_TOOL, lambda: source.get_logs(state["service"], gap, None)
    )
    earliest = sorted(lines, key=lambda line: line.timestamp)[:MAX_LOG_LINES_AFTER_DEPLOY]
    return earliest, actions


def config_was_read(state: IncidentState) -> bool:
    """True when an earlier round already read the config successfully."""
    return any(action.tool == "get_config" and action.ok for action in state["actions"])


class ConfigSnapshot(BaseModel):
    """The service's current configuration as one evidence item; values are untrusted data."""

    id: str = CONFIG_EVIDENCE_ID
    values: dict[str, ConfigValue]


@runtime_checkable
class ListsMetrics(Protocol):
    """An optional source capability: name every metric series the service publishes."""

    def list_metrics(self, service: str) -> list[str]: ...


def metric_names(source: EvidenceSource, service: str) -> list[str]:
    """The catalogue, then the service's own series names when the source can list them, at most
    `MAX_METRIC_SERIES` in all. A listing that fails fails the whole read, which is retried."""
    names = list(METRIC_CATALOGUE)
    if isinstance(source, ListsMetrics):
        names += [name for name in source.list_metrics(service) if name not in names]
    return names[:MAX_METRIC_SERIES]


def window_for(state: IncidentState) -> Window:
    """Three hours times (loops + 1) before the incident opened; each loop looks further back."""
    return Window(
        start=state["opened_at"] - EVIDENCE_WINDOW * (state["loops"] + 1), end=state["opened_at"]
    )


def source_read_attempts(state: IncidentState) -> int:
    """How many source read attempts the state records, failed attempts included."""
    return sum(1 for action in state["actions"] if action.tool in ALL_SOURCE_READ_TOOLS)


def every_source_read_failed(state: IncidentState) -> bool:
    """True when the state records at least one source read attempt and none succeeded."""
    reads = [action for action in state["actions"] if action.tool in ALL_SOURCE_READ_TOOLS]
    return bool(reads) and not any(action.ok for action in reads)


def unreachable_sources(state: IncidentState) -> list[SourceName]:
    """Sources with at least one recorded read attempt, every one of which failed."""
    unreachable: list[SourceName] = []
    for source, tools in SOURCE_READ_TOOLS.items():
        attempts = [action for action in state["actions"] if action.tool in tools]
        if attempts and not any(action.ok for action in attempts):
            unreachable.append(source)
    return unreachable


def read_with_one_retry(
    tool: str, call: Callable[[], list[SourceItem]], attempts: int = READ_ATTEMPTS
) -> tuple[list[SourceItem], list[Action]]:
    """Run `call` up to `attempts` times; return its items and one `Action` per attempt.

    Every ordinary exception is caught and recorded with its type name, because a dead source must
    not fail the run. After the last failed attempt the items are empty.
    """
    actions: list[Action] = []
    for attempt in range(1, attempts + 1):
        started = time.perf_counter()
        try:
            items = call()
        except Exception as error:
            actions.append(timed_read_action(tool, started, attempt, error))
            continue
        actions.append(timed_read_action(tool, started, attempt, None))
        return items, actions
    return [], actions


def timed_read_action(tool: str, started: float, attempt: int, error: Exception | None) -> Action:
    return Action(
        tool=tool,
        ok=error is None,
        latency_ms=(time.perf_counter() - started) * 1000,
        detail=None if error is None else type(error).__name__,
        attempt=attempt,
    )


def as_evidence_list(
    items: list[SourceItem], source_method: str, kind: EvidenceKind
) -> list[Evidence]:
    return [as_evidence(item, source_method, kind) for item in items]


def as_evidence(item: BaseModel, source_method: str, kind: EvidenceKind) -> Evidence:
    """Copy a source item into `Evidence`, keeping its id and neutralising its delimiters."""
    payload = neutralise_delimiters(item.model_dump(mode="json"))
    return Evidence(
        id=payload["id"],
        source=source_method,
        kind=kind,
        payload=payload,
        collected_at=datetime.now(UTC),
    )
