"""The gap sealed scoring 6 (December 2026, 30 fresh incidents, frozen commit 0eefac4) found,
pinned here.

s24: a rerun filled an empty route list, but every stop came out plotted outside the service
area. The ratio that showed it had sat at 0 all morning, so it never moved during the incident,
and verify only read back the service's own series that had moved. Verify called the incident
cleared. It now also reads every own series that held steady, and fails when one leaves the band
it kept to before the opening.
"""

from datetime import timedelta
from pathlib import Path

from langchain_core.runnables import RunnableConfig

from agentops.actions.audit import AuditLog
from agentops.actions.registry import default_registry
from agentops.nodes.verify import (
    holds_steady,
    judge,
    own_series_excursions,
    own_series_steady_bands,
    verify,
)
from agentops.sources.base import Point, Series, Window
from tests.test_evidence_nodes import OPENED_AT, RecordingSource
from tests.test_sealed_one_fixes import after, series, state_with


def test_an_own_series_that_held_steady_is_found_with_its_band() -> None:
    state = state_with(
        series("out_of_area_stop_ratio", [0.0, 0.0, 0.0]),
        series("queue_depth", [100, 110, 120, 105]),
        series("routes_published", [30, 31, 0, 0]),
        series("error_rate", [0.001, 0.4]),
    )

    assert own_series_steady_bands(state, own_series_excursions(state)) == {
        "out_of_area_stop_ratio": (0.0, 0.0),
        "queue_depth": (100.0, 120.0),
    }


def test_a_series_that_was_zero_throughout_holds_steady_only_at_zero() -> None:
    assert holds_steady(0, (0, 0))
    assert not holds_steady(1.0, (0, 0))
    assert not holds_steady(0.02, (0, 0))


def test_a_series_holds_steady_within_the_moved_factor_of_its_band() -> None:
    assert holds_steady(150, (100, 120))
    assert holds_steady(70, (100, 120))
    assert not holds_steady(181, (100, 120))
    assert not holds_steady(66, (100, 120))
    assert holds_steady(0, (0, 4))
    assert not holds_steady(7, (0, 4))


def test_verify_fails_when_a_steady_series_breaks_after_the_action() -> None:
    steady = {"out_of_area_stop_ratio": (0.0, 0.0)}

    broken = judge([after("out_of_area_stop_ratio", 1.0)], [], [], {}, {}, {}, steady)
    assert broken.cleared is False
    assert broken.unhealthy_metrics == ["out_of_area_stop_ratio"]
    assert judge([after("out_of_area_stop_ratio", 0.0)], [], [], {}, {}, {}, steady).cleared


class NamesSource(RecordingSource):
    """A recording source that also remembers which metrics verify asked for."""

    def __init__(self, series: list[Series]) -> None:
        super().__init__(series=series)
        self.names: list[str] = []

    def get_metrics(self, service: str, names: list[str], window: Window) -> list[Series]:
        self.names = list(names)
        return [item for item in super().get_metrics(service, names, window) if item.name in names]


def test_verify_reads_back_the_series_that_held_steady_and_is_not_cleared(tmp_path: Path) -> None:
    state = state_with(
        series("out_of_area_stop_ratio", [0.0, 0.0, 0.0]),
        series("routes_published", [30, 31, 0, 0]),
    )
    later = OPENED_AT + timedelta(minutes=10)
    source = NamesSource(
        [
            Series(
                id="m-r", name="routes_published", unit="count", points=[Point(at=later, value=30)]
            ),
            Series(
                id="m-o",
                name="out_of_area_stop_ratio",
                unit="ratio",
                points=[Point(at=later, value=1.0)],
            ),
        ]
    )
    config: RunnableConfig = {"configurable": {"thread_id": state["incident_id"]}}

    update = verify(
        state, config, source=source, audit=AuditLog(tmp_path), registry=default_registry()
    )

    assert "out_of_area_stop_ratio" in source.names
    assert update.get("status") != "verifying"
