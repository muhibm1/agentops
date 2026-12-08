"""Gaps sealed scoring 1 (December 2026, 30 fresh incidents, frozen commit 75020f1) found, each
pinned here.

1. s05: verify judged only the eight catalogue metrics, so it called the incident fixed while the
   service's own upload error rate stayed at 43%. Verify now re-reads every series of the
   service's own that clearly moved during the incident and needs it back near where it began.
2. s25: triage named only a deploy hypothesis, so the router never asked metrics and a rollback
   was proposed with no measurement of the symptom. Metrics are now asked in the first round.
3. s20: after fixing the main fault, the second loop renamed the incident's root cause to an
   independent remaining fault. The root cause is now the one behind the first reported symptom.
"""

from datetime import timedelta

from agentops.nodes.evidence import METRIC_CATALOGUE, as_evidence
from agentops.nodes.rca import rca_stable_instructions
from agentops.nodes.router import ALWAYS_READ_ONCE, sources_to_ask
from agentops.nodes.verify import (
    EXCURSION_RECOVERY_SHARE,
    judge,
    moved,
    own_series_excursions,
    read_post_action_signals,
    recovered_from_excursion,
)
from agentops.sources.base import Point, Series
from agentops.state import Action, Hypothesis, new_incident
from tests.test_evidence_nodes import OPENED_AT, RecordingSource


def series(name: str, values: list[float], *, start_minutes_before: int = 60) -> Series:
    """A series with one point every ten minutes, the first `start_minutes_before` minutes
    before the incident opened."""
    return Series(
        id=f"metric-{name}",
        name=name,
        unit="ratio",
        points=[
            Point(
                at=OPENED_AT - timedelta(minutes=start_minutes_before - 10 * index),
                value=value,
            )
            for index, value in enumerate(values)
        ],
    )


def after(name: str, value: float) -> Series:
    """One reading of `name` ten minutes after the incident opened."""
    return Series(
        id=f"metric-{name}",
        name=name,
        unit="ratio",
        points=[Point(at=OPENED_AT + timedelta(minutes=10), value=value)],
    )


def state_with(*items: Series):  # type: ignore[no-untyped-def]
    state = new_incident("exam-proctoring", ["upload error", "sluggish"], opened_at=OPENED_AT)
    state["evidence"] = [as_evidence(item, "get_metrics", "metric") for item in items]
    return state


# 1. Verify and the service's own series.


def test_an_own_series_that_moved_is_found_with_its_first_reading_and_its_excursion() -> None:
    state = state_with(series("snapshot_upload_error_rate", [0.003, 0.004, 0.41, 0.43]))

    assert own_series_excursions(state) == {"snapshot_upload_error_rate": (0.003, 0.43)}


def test_an_own_series_that_did_not_move_is_left_out() -> None:
    state = state_with(series("queue_depth", [100, 110, 120, 105]))

    assert own_series_excursions(state) == {}


def test_catalogue_series_keep_their_declared_ranges_and_are_not_excursions() -> None:
    state = state_with(series("error_rate", [0.001, 0.4]))

    assert own_series_excursions(state) == {}


def test_a_series_that_dropped_counts_as_moved() -> None:
    # A volume that falls is as much a symptom as a rate that rises.
    state = state_with(series("orders_placed", [120, 118, 30, 25]))

    assert own_series_excursions(state) == {"orders_placed": (120, 25)}


def test_readings_after_the_incident_opened_and_verify_readings_never_count() -> None:
    state = state_with(series("snapshot_upload_error_rate", [0.003, 0.003]))
    late = after("snapshot_upload_error_rate", 0.5)
    state["evidence"] += [
        as_evidence(late, "get_metrics", "metric"),
        as_evidence(late, "verify_get_metrics", "metric").model_copy(
            update={"id": "verify-1-metric-snapshot_upload_error_rate"}
        ),
    ]

    assert own_series_excursions(state) == {}


def test_moved_needs_one_and_a_half_times_either_way_or_any_move_from_zero() -> None:
    assert moved(0.0, 0.35)
    assert not moved(0.0, 0.0)
    assert moved(0.2, 0.31)
    assert not moved(0.2, 0.29)
    assert moved(120, 80)
    assert not moved(120, 81)


def test_recovered_means_back_within_a_tenth_of_the_excursion() -> None:
    excursion = (0.003, 0.43)
    limit = 0.003 + EXCURSION_RECOVERY_SHARE * (0.43 - 0.003)

    assert recovered_from_excursion(0.004, excursion)
    assert recovered_from_excursion(limit - 1e-9, excursion)
    assert not recovered_from_excursion(limit + 1e-6, excursion)
    assert not recovered_from_excursion(0.43, excursion)


def test_verify_is_not_cleared_while_a_moved_own_series_stays_broken() -> None:
    # Sealed s05: pausing the neighbour fixed latency, the upload errors stayed at 43%.
    excursions = {"snapshot_upload_error_rate": (0.003, 0.43)}
    readings = [after("p99_latency_ms", 360), after("snapshot_upload_error_rate", 0.43)]

    result = judge(readings, [], [], {}, excursions)

    assert result.cleared is False
    assert result.unhealthy_metrics == ["snapshot_upload_error_rate"]


def test_verify_clears_once_the_moved_own_series_is_back() -> None:
    excursions = {"snapshot_upload_error_rate": (0.003, 0.43)}
    readings = [after("p99_latency_ms", 360), after("snapshot_upload_error_rate", 0.004)]

    assert judge(readings, [], [], {}, excursions).cleared is True


def test_an_own_series_verify_has_no_excursion_for_is_still_not_judged_healthy() -> None:
    # Unchanged rule: a series with no range and no known starting point cannot be judged, and
    # "cannot judge" is never "healthy".
    assert judge([after("queue_depth", 5)], [], [], {}, {}).cleared is False


class AskedNames(RecordingSource):
    def __init__(self) -> None:
        super().__init__()
        self.asked: list[list[str]] = []

    def get_metrics(self, service, names, window):  # type: ignore[no-untyped-def]
        self.asked.append(list(names))
        return super().get_metrics(service, names, window)


def test_verify_reads_the_catalogue_and_the_moved_own_series() -> None:
    source = AskedNames()
    state = new_incident("exam-proctoring", ["upload error"], opened_at=OPENED_AT)

    read_post_action_signals(
        state, source, timedelta(minutes=30), ["snapshot_upload_error_rate", "error_rate"]
    )

    assert source.asked == [[*METRIC_CATALOGUE, "snapshot_upload_error_rate"]]


# 2. Metrics are always read in the first round.


def test_metrics_are_asked_in_the_first_round_when_only_a_deploy_is_suspected() -> None:
    state = new_incident("recipes", ["search errors"], opened_at=OPENED_AT)
    state["hypotheses"] = [Hypothesis(name="recent_deploy_regression", score=0.75)]

    assert "metrics" in ALWAYS_READ_ONCE
    assert sources_to_ask(state) == ["logs", "deploys", "metrics"]


def test_metrics_with_no_hypothesis_for_them_are_not_asked_again_after_one_round() -> None:
    state = new_incident("recipes", ["search errors"], opened_at=OPENED_AT)
    state["hypotheses"] = [Hypothesis(name="recent_deploy_regression", score=0.75)]
    state["actions"] = [Action(tool="get_metrics", ok=True, attempt=1, latency_ms=1.0)]

    assert "metrics" not in sources_to_ask(state)


# 3. The root cause is the one behind the first reported symptom.


def test_independent_faults_are_ranked_by_the_first_reported_symptom() -> None:
    instructions = rca_stable_instructions()

    assert "When they are independent, the root cause is the one behind the first" in instructions
    assert "symptom reported, whichever began first" in instructions


def test_after_a_fix_the_incident_keeps_its_cause_while_the_first_symptom_is_gone() -> None:
    instructions = rca_stable_instructions()

    assert "and the first symptom reported is gone, the acted-on cause is still" in instructions
    assert "or is a second, independent fault: keep its label and score" in instructions
    assert "If the first symptom reported is still there and an independent fault" in instructions
