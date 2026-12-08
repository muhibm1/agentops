"""The router: which evidence sources to ask next, decided by code from the state alone
(increment-2 ADR 0003).

A source scores one point for each open hypothesis (score at or above 0.2) it can confirm or rule
out, judged by keywords that start a `_`-separated word of the hypothesis name, or that word minus
a leading mis, re or un. Sources are ordered by score, then logs, metrics, deploys.
Metrics are asked in the first round even when no hypothesis points to them. A source that
already holds evidence or was asked in two rounds is dropped. The longest prefix
whose nominal cost, times the read attempts each source may make, fits the remaining budget is
kept, so a round can never record more reads than the budget holds (ADR 0004).
"""

from langgraph.types import Send

from agentops.nodes.evidence import (
    READ_ATTEMPTS,
    SOURCE_READ_TOOLS,
    SourceName,
    config_was_read,
    source_read_attempts,
)
from agentops.state import INITIAL_INVESTIGATION_BUDGET, Hypothesis, IncidentState

OPEN_HYPOTHESIS_MIN_SCORE = 0.2
MAX_ROUNDS_PER_SOURCE = 2
WORD_PREFIXES = ("mis", "re", "un")
SOURCE_ORDER: tuple[SourceName, ...] = ("logs", "metrics", "deploys")
# Deploys: deployments, plus config and the logs after an older deploy in the first round only.
NOMINAL_COST: dict[SourceName, int] = {"logs": 1, "metrics": 2, "deploys": 3}
# Sources asked in the first round whatever the hypotheses: metrics, because verify judges
# recovery against the levels they show before the incident, and a fix proposed without them
# would rest on no measurement of the symptom it is meant to clear.
ALWAYS_READ_ONCE: frozenset[SourceName] = frozenset({"metrics"})
METRIC_KEYWORDS = (
    "saturation",
    "pool",
    "latency",
    "cpu",
    "memory",
    "capacity",
    "throughput",
    "timeout",
    "dependency",
    "upstream",
    "downstream",
    "neighbour",
    "neighbor",
    "lag",
    "volume",
    "row",
    "partition",
)
DEPLOY_KEYWORDS = (
    "deploy",
    "release",
    "version",
    "rollout",
    "regression",
    "config",
    "migration",
    "schema",
)


def route_to_sources(state: IncidentState) -> list[Send] | str:
    """The conditional edge after triage: one `Send` per source to ask, or `merge` if none."""
    sources = affordable(state, sources_to_ask(state))
    if not sources:
        return "merge"
    return [Send(source, state) for source in sources]


def score_sources(hypotheses: list[Hypothesis]) -> dict[SourceName, int]:
    """How many open hypotheses each source can confirm or rule out."""
    scores: dict[SourceName, int] = {source: 0 for source in SOURCE_ORDER}
    for hypothesis in hypotheses:
        if hypothesis.score < OPEN_HYPOTHESIS_MIN_SCORE:
            continue
        for source in sources_able_to_judge(hypothesis.name):
            scores[source] += 1
    return scores


def sources_to_ask(state: IncidentState) -> list[SourceName]:
    """Sources worth asking, best first, before the budget is considered."""
    scores = score_sources(state["hypotheses"])
    candidates: list[SourceName] = [
        source
        for source in SOURCE_ORDER
        if (scores[source] > 0 or (source in ALWAYS_READ_ONCE and rounds_asked(state, source) == 0))
        and not holds_evidence(state, source)
        and rounds_asked(state, source) < MAX_ROUNDS_PER_SOURCE
    ]

    def highest_score_first(source: SourceName) -> int:
        return -scores[source]

    return sorted(candidates, key=highest_score_first)


def affordable(state: IncidentState, sources: list[SourceName]) -> list[SourceName]:
    """The longest prefix of `sources` that fits the reads left in the budget, each reserving its
    nominal cost for every attempt it may make, so failed reads and retries cannot overspend."""
    reads_left = INITIAL_INVESTIGATION_BUDGET - source_read_attempts(state)
    kept: list[SourceName] = []
    for source in sources:
        reads_left -= nominal_cost(state, source) * READ_ATTEMPTS
        if reads_left < 0:
            break
        kept.append(source)
    return kept


def nominal_cost(state: IncidentState, source: SourceName) -> int:
    """Reads one round of `source` makes: deploys reads config and the logs after an older
    deploy only until it has the config once."""
    if source == "deploys" and config_was_read(state):
        return NOMINAL_COST[source] - 2
    return NOMINAL_COST[source]


def rounds_asked(state: IncidentState, source: SourceName) -> int:
    """Rounds in which `source` was asked: its first read succeeded or used its last attempt."""
    first_read = SOURCE_READ_TOOLS[source][0]
    return sum(
        1
        for action in state["actions"]
        if action.tool == first_read and (action.ok or action.attempt >= READ_ATTEMPTS)
    )


def holds_evidence(state: IncidentState, source: SourceName) -> bool:
    """True when `source` returned a signal from the window. The config snapshot does not count:
    it is current state, there on every read, and a wider window cannot change it."""
    return any(
        item.source in SOURCE_READ_TOOLS[source] and item.kind != "config"
        for item in state["evidence"]
    )


def sources_able_to_judge(hypothesis_name: str) -> list[SourceName]:
    tokens = hypothesis_name.lower().split("_")
    about_metrics = names_keyword(tokens, METRIC_KEYWORDS)
    about_deploys = names_keyword(tokens, DEPLOY_KEYWORDS)
    if not about_metrics and not about_deploys:
        return list(SOURCE_ORDER)
    judges: list[SourceName] = ["logs"]
    if about_metrics:
        judges.append("metrics")
    if about_deploys:
        judges.append("deploys")
    return judges


def deciding_sources(hypothesis_name: str) -> list[SourceName]:
    """The sources that can settle a hypothesis: the specific ones its name points to (metrics,
    deploys), or all three when it names no keyword. Logs are read for every hypothesis, so they
    settle one only when nothing more specific can."""
    tokens = hypothesis_name.lower().split("_")
    specific: list[SourceName] = []
    if names_keyword(tokens, METRIC_KEYWORDS):
        specific.append("metrics")
    if names_keyword(tokens, DEPLOY_KEYWORDS):
        specific.append("deploys")
    return specific or list(SOURCE_ORDER)


def names_keyword(name_tokens: list[str], keywords: tuple[str, ...]) -> bool:
    """True when a `_`-separated token of the name, or the token with one leading `mis`, `re` or
    `un` removed, starts with a keyword. 'deployment', 'redeploy' and 'misconfigured' match;
    'conversion' does not match 'version' and 'thrown' does not match 'row'."""
    words = [word for token in name_tokens for word in with_prefix_removed(token)]
    return any(word.startswith(keyword) for word in words for keyword in keywords)


def with_prefix_removed(token: str) -> list[str]:
    return [token] + [
        token.removeprefix(prefix) for prefix in WORD_PREFIXES if token.startswith(prefix)
    ]
