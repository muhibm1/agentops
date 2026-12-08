"""Gaps sealed scoring 2 (December 2026, 30 fresh incidents, frozen commit aa81554) found, each
pinned here.

1. s22, s26: verify judged an own series' recovery in both directions, so a series that came
   back better than its first reading (sales above, latency below) counted as still broken.
2. s06: verify kept counting an error line it had already read before the second fix.
3. s18, s02, s19: the RCA instructions did not say when to relieve the fault behind the
   symptoms, when a busy disk is disk_saturation, or when an old deploy is not the cause.
4. Practice round 7 on spent set 2 cases: s18, a cache still refilling after the pool fix, was
   judged unrecovered; s19 proposed a rollback the runbook was bound to refuse, because the
   prompt did not say when each action runs.
"""

from agentops.actions.registry import default_registry, describe_actions
from agentops.nodes.evidence import as_evidence
from agentops.nodes.rca import rca_stable_instructions
from agentops.nodes.verify import (
    judge,
    recovered_from_excursion,
    still_recovering,
    unjudged_lines,
)
from agentops.sources.base import LogLine
from agentops.state import new_incident
from tests.test_evidence_nodes import OPENED_AT
from tests.test_sealed_one_fixes import after

# 1. Recovery is judged on the side the series broke toward.


def test_a_rate_that_rose_is_recovered_below_its_first_reading_too() -> None:
    # Sealed s26: p95 latency 1,400 ms, up to 2,500, then 410 after both fixes.
    assert recovered_from_excursion(410, (1400, 2500))
    assert recovered_from_excursion(1500, (1400, 2500))
    assert not recovered_from_excursion(1600, (1400, 2500))


def test_a_volume_that_fell_is_recovered_above_its_first_reading_too() -> None:
    # Sealed s22: card sales 14 a minute, down to 5, then 23 after the circuit breaker.
    assert recovered_from_excursion(23, (14, 5))
    assert recovered_from_excursion(13.2, (14, 5))
    assert not recovered_from_excursion(12, (14, 5))


def test_a_series_still_at_its_worst_is_not_recovered_either_way() -> None:
    assert not recovered_from_excursion(0.43, (0.003, 0.43))
    assert not recovered_from_excursion(5, (14, 5))


def test_verify_clears_when_sales_come_back_above_where_they_started() -> None:
    excursions = {"passes_sold_per_min": (14.0, 5.0)}

    assert judge([after("passes_sold_per_min", 23)], [], [], {}, excursions).cleared is True


# 2. An error line an earlier verify round read does not count again.


def line(line_id: str, level: str) -> LogLine:
    return LogLine(
        id=line_id,
        timestamp=OPENED_AT,
        level=level,
        message="MessageRejected: invalid character",
        service="wedding-registry",
    )


def test_an_error_line_read_by_an_earlier_verify_round_is_left_out() -> None:
    # Sealed s06: log-102 was read after the first fix; the rollback then cleared the fault.
    state = new_incident("wedding-registry", ["checkout timeouts"], opened_at=OPENED_AT)
    old = line("log-102", "ERROR")
    state["evidence"] = [
        as_evidence(old, "verify_get_logs", "log").model_copy(update={"id": "verify-1-log-102"})
    ]
    fresh = line("log-105", "ERROR")

    assert [item.id for item in unjudged_lines(state, [old, fresh])] == ["log-105"]


def test_an_error_line_from_the_investigation_itself_still_counts() -> None:
    # Only verify's own earlier reads are history; a line the investigation read is not.
    state = new_incident("wedding-registry", ["checkout timeouts"], opened_at=OPENED_AT)
    seen = line("log-102", "ERROR")
    state["evidence"] = [as_evidence(seen, "get_logs", "log")]

    assert unjudged_lines(state, [seen]) == [seen]


# 3. The RCA instructions draw the three boundaries.


def test_the_fault_behind_the_symptoms_is_relieved_when_the_cause_has_no_action() -> None:
    instructions = rca_stable_instructions()

    assert "If no runbook action fixes it but one clears a fault that follows from it" in (
        instructions
    )
    assert "and directly produces the reported symptoms" in instructions
    assert "keep" in instructions and "the root cause's label" in instructions


def test_a_disk_at_its_limit_is_disk_saturation_whoever_filled_it() -> None:
    instructions = rca_stable_instructions()

    assert "the root cause is disk_saturation, even when another workload filled it" in (
        instructions
    )
    assert "while no disk is at its limit" in instructions


def test_an_old_deploy_behind_a_slow_fault_is_evidence_not_the_cause() -> None:
    instructions = rca_stable_instructions()

    assert "A deploy is the root cause only when the symptoms begin soon after it" in (instructions)
    assert "is named by its mechanism" in instructions


# 4. Practice round 7 (spent set 2 cases): a cache still refilling after the pool fix, and a
# rollback proposed for a deploy far past its runbook limit.


def test_a_series_still_mending_steadily_counts_as_recovering() -> None:
    # Sealed s18: hit ratio 0.97 before, 0.04 at the failover, then 0.21, 0.40, 0.70.
    assert still_recovering([0.04, 0.21, 0.40, 0.70], (0.97, 0.04))
    assert still_recovering([11800, 6000, 3000], (380, 11800))


def test_a_series_that_stalls_turns_back_or_has_barely_moved_is_not_recovering() -> None:
    assert not still_recovering([0.04, 0.40, 0.40, 0.70], (0.97, 0.04))
    assert not still_recovering([0.04, 0.70, 0.60], (0.97, 0.04))
    assert not still_recovering([0.04, 0.20, 0.40], (0.97, 0.04))
    assert not still_recovering([0.04, 0.70], (0.97, 0.04))
    assert not still_recovering([0.21, 0.40, 0.70], (0.97, 0.04))


def test_verify_clears_a_refilling_cache_once_the_symptom_is_gone() -> None:
    excursions = {"cache_hit_ratio": (0.97, 0.04), "p95_latency_ms": (380.0, 11800.0)}
    trends = {"cache_hit_ratio": [0.04, 0.21, 0.40], "p95_latency_ms": [11800, 10400, 9600]}
    readings = [after("cache_hit_ratio", 0.7), after("p95_latency_ms", 520)]

    assert judge(readings, [], [], {}, excursions, trends).cleared is True
    assert judge(readings, [], [], {}, excursions).cleared is False


def test_the_action_line_says_when_each_action_runs() -> None:
    line = describe_actions(default_registry())

    assert "runs only when: the deployment was made within the last 120 minutes" in line
    assert "db_pool_utilisation is above 0.85" in line


def test_the_rca_instructions_treat_a_refused_action_as_none() -> None:
    assert "will be refused, so treat it as no action" in rca_stable_instructions()
