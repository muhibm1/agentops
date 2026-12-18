"""The three gaps sealed scoring 7 (December 2026, 30 fresh incidents, frozen commit 7c43d27)
found, pinned here. Each sent an incident the agent had diagnosed and fixed to a person.

s03: a rollback cleared the fault, but a publish latency that swings between 90 and 310 ms on
an ordinary day had dipped before the incident opened. Verify read the dip as a fault and a
healthy 180 ms after the fix as "not recovered". A series that swings both ways around its
start is now judged against the band it kept to.

s26: two faults overlapped. After the second fix, verify judged again a slow address lookup
reading it had already read after the first fix. A reading from before the latest action says
nothing about that action, so each round now judges only readings it has not read before.

s13: the model named the right cause and fix and also listed a cause triage never raised, a
deploy, only to rule it out, citing the evidence against it. The check for added causes wanted
supporting evidence, so the whole answer was refused three times. A cause that is not the
named root cause may now cite what rules it out.
"""

from datetime import timedelta

import pytest

from agentops.nodes.evidence import as_evidence
from agentops.nodes.rca import RcaConsistencyError, check_consistent_with_triage
from agentops.nodes.verify import (
    METRICS_TOOL,
    holds_steady,
    judge,
    own_series_excursions,
    own_series_steady_bands,
    unjudged_series,
)
from agentops.sources.base import Point, Series
from agentops.state import RCA, Hypothesis, RcaOutput
from tests.test_evidence_nodes import OPENED_AT
from tests.test_sealed_one_fixes import after, series, state_with

# s03: a series that swings both ways.


def test_a_series_that_swings_both_ways_around_its_start_is_not_an_excursion() -> None:
    state = state_with(series("telemetry_publish_p99_ms", [240, 90, 220, 310, 110]))

    excursions = own_series_excursions(state)
    assert excursions == {}
    assert own_series_steady_bands(state, excursions) == {"telemetry_publish_p99_ms": (90, 310)}


def test_a_reading_inside_the_swinging_series_band_is_healthy() -> None:
    steady = {"telemetry_publish_p99_ms": (90.0, 310.0)}

    assert judge([after("telemetry_publish_p99_ms", 180)], [], [], {}, {}, {}, steady).cleared
    assert holds_steady(180, (90, 310))
    assert not holds_steady(900, (90, 310))


def test_a_series_that_broke_one_way_and_dipped_part_way_back_is_still_an_excursion() -> None:
    # An error rate that flaps while the fault is live never goes below where it started.
    state = state_with(series("upload_error_rate", [0.003, 0.43, 0.05, 0.40]))

    assert own_series_excursions(state) == {"upload_error_rate": (0.003, 0.43)}


def test_a_series_that_dropped_and_stayed_down_is_still_an_excursion() -> None:
    state = state_with(series("orders_placed", [120, 118, 30, 25]))

    assert own_series_excursions(state) == {"orders_placed": (120, 25)}


def test_a_swing_before_the_farthest_reading_does_not_hide_the_excursion() -> None:
    state = state_with(series("queue_wait_ms", [200, 120, 900, 950]))

    assert own_series_excursions(state) == {"queue_wait_ms": (200, 950)}


# s26: readings an earlier round already read.


def reading(name: str, minutes_after: int, value: float) -> Series:
    return Series(
        id=f"metric-{name}",
        name=name,
        unit="ratio",
        points=[Point(at=OPENED_AT + timedelta(minutes=minutes_after), value=value)],
    )


def state_after_one_round(*read_in_round_one: Series):  # type: ignore[no-untyped-def]
    state = state_with(series("address_lookup_p99_ms", [240, 8000, 8000]))
    state["evidence"] = [
        *state["evidence"],
        *(
            as_evidence(item, METRICS_TOOL, "metric").model_copy(
                update={"id": f"verify-1-{item.id}"}
            )
            for item in read_in_round_one
        ),
    ]
    return state


def test_a_reading_an_earlier_round_read_is_not_judged_again() -> None:
    stale = reading("address_lookup_p99_ms", 11, 8000)
    state = state_after_one_round(stale)

    fresh = reading("registration_failure_rate", 26, 0.0)
    assert unjudged_series(state, [stale, fresh]) == [fresh]


def test_only_the_new_readings_of_a_series_are_judged() -> None:
    state = state_after_one_round(reading("address_lookup_p99_ms", 11, 8000))
    both = Series(
        id="metric-address_lookup_p99_ms",
        name="address_lookup_p99_ms",
        unit="ms",
        points=[
            Point(at=OPENED_AT + timedelta(minutes=11), value=8000),
            Point(at=OPENED_AT + timedelta(minutes=26), value=7900),
        ],
    )

    (left,) = unjudged_series(state, [both])
    assert [point.value for point in left.points] == [7900]
    # The fault is still there in a new reading, so the round is still not cleared.
    excursions = own_series_excursions(state)
    assert not judge([left], [], [], {}, excursions, {}, {}).cleared


def test_the_first_round_judges_every_reading() -> None:
    state = state_with(series("address_lookup_p99_ms", [240, 8000, 8000]))
    first = reading("address_lookup_p99_ms", 11, 8000)

    assert unjudged_series(state, [first]) == [first]


# s13: a cause raised only to be ruled out.


def triage_state():  # type: ignore[no-untyped-def]
    state = state_with()
    state["hypotheses"] = [
        Hypothesis(name="ingestion_job_failure", score=0.3),
        Hypothesis(name="late_upstream_partition", score=0.45),
    ]
    return state


def answer(added: Hypothesis, label: str = "ingestion_job_failure") -> RcaOutput:
    return RcaOutput(
        hypotheses=[
            Hypothesis(name="ingestion_job_failure", score=0.93, supporting_evidence=["log-004"]),
            Hypothesis(name="late_upstream_partition", score=0.2),
            added,
        ],
        root_cause=RCA(label=label, explanation="The export failed.", evidence_ids=["log-004"]),
        remediation=None,
    )


def test_an_added_cause_that_is_ruled_out_may_cite_only_what_rules_it_out() -> None:
    ruled_out = Hypothesis(
        name="recent_deploy_regression", score=0.03, contradicting_evidence=["deploy-3300"]
    )

    check_consistent_with_triage(answer(ruled_out), triage_state())


def test_an_added_cause_that_cites_nothing_is_still_refused() -> None:
    with pytest.raises(RcaConsistencyError):
        check_consistent_with_triage(
            answer(Hypothesis(name="recent_deploy_regression", score=0.03)), triage_state()
        )


def test_an_added_root_cause_must_cite_what_supports_it() -> None:
    added = Hypothesis(
        name="recent_deploy_regression", score=0.95, contradicting_evidence=["deploy-3300"]
    )

    with pytest.raises(RcaConsistencyError):
        check_consistent_with_triage(
            answer(added, label="recent_deploy_regression"), triage_state()
        )
