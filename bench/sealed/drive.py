"""Run one system on one scenario with every model turn answered outside this process.

    python -m sealed.drive run   --system graph|hitl --scenario FILE --work W
    python -m sealed.drive judge --scenario FILE --work W

`run` replays the whole run from its start each time. It exits 3 and prints the request path
when a model turn has no answer yet (W/model/requests/<key>.json), or exits 0 and writes
W/outcome.json (the `RunOutcome` and every deterministic evaluator) once the run ends. Both
systems get the same treatment: AgentOps' graph through `HandoffChatModel`, the plain LangChain
agent (`create_agent` with `HumanInTheLoopMiddleware`) through `HandoffToolModel`. Every
approval pause is approved, as in `agentops eval`.

`judge` grades a finished graph run's explanation with the project's own judge prompt; its
turns go to W/judge/, kept apart because the judge sees the grading key.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import tempfile
import time
from contextlib import closing
from pathlib import Path

from langgraph.checkpoint.sqlite import SqliteSaver
from live.handoff import AnswerNeeded, HandoffChatModel

from agentops.actions.audit import AuditLog
from agentops.actions.registry import default_registry
from agentops.baseline import run_baseline
from agentops.evals.judge import judge_with_usage
from agentops.evals.outcome import RunOutcome, inputs_for, outcome_from_state, reference_for
from agentops.evals.run import (
    RECURSION_LIMIT,
    evidence_ids_at_proposal,
    graded,
    outcome_from_baseline,
)
from agentops.graph import build_graph, checkpoint_serializer
from agentops.models import GRAPH_ROLES
from agentops.sources.scenario import Scenario, load_scenario
from agentops.sources.simulator import SimulatorSource
from agentops.state import IncidentState, new_incident

from .handoff_tools import HandoffToolModel


def run_graph(scenario: Scenario, folder: Path) -> RunOutcome:
    registry = default_registry()
    model = HandoffChatModel(folder=folder)
    incident = new_incident(
        scenario.service,
        scenario.symptoms,
        opened_at=scenario.incident_time,
        incident_id=f"inc-{scenario.id}",
        scenario_id="sealed",
    )
    config = {
        "configurable": {"thread_id": incident["incident_id"]},
        "recursion_limit": RECURSION_LIMIT,
    }
    started = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="sealed-") as run_dir:
        connection = sqlite3.connect(Path(run_dir) / "c.sqlite", check_same_thread=False)
        with closing(connection):
            graph = build_graph(
                SimulatorSource(scenario),
                dict.fromkeys(GRAPH_ROLES, model),  # type: ignore[arg-type]
                registry,
                AuditLog(Path(run_dir)),
                SqliteSaver(connection, serde=checkpoint_serializer()),
            )
            evidence_ids = evidence_ids_at_proposal(graph, incident, config)  # type: ignore[arg-type]
            state = IncidentState(**graph.get_state(config).values)  # type: ignore[arg-type]
    outcome = outcome_from_state(
        state, evidence_ids, started, time.perf_counter(), registry=registry
    )
    # The model never sees the file id (it hints at the cause); the report names it.
    return outcome.model_copy(update={"scenario_id": scenario.id})


def run_hitl(scenario: Scenario, folder: Path) -> RunOutcome:
    started = time.perf_counter()
    run = run_baseline(
        scenario,
        HandoffToolModel(folder=folder),
        incident_id=f"inc-{scenario.id}",
        human_approval=True,
    )
    return outcome_from_baseline(run, started, time.perf_counter(), system="hitl")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("cmd", choices=["run", "judge"])
    p.add_argument("--system", choices=["graph", "hitl"], default="graph")
    p.add_argument("--scenario", required=True)
    p.add_argument("--work", required=True)
    a = p.parse_args()
    scenario = load_scenario(Path(a.scenario))
    work = Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    if a.cmd == "run":
        folder = work / "model"
        try:
            outcome = (run_graph if a.system == "graph" else run_hitl)(scenario, folder)
        except AnswerNeeded as need:
            print(
                json.dumps(
                    {
                        "status": "needs_answer",
                        "request": str(folder / "requests" / f"{need.key}.json"),
                        "key": need.key,
                    }
                )
            )
            sys.exit(3)
        result = {
            "outcome": outcome.model_dump(mode="json"),
            "evaluators": graded(scenario, outcome),
        }
        (work / "outcome.json").write_text(json.dumps(result, indent=1, default=str) + "\n")
        print(json.dumps({"status": "done"}))
        return
    done = json.loads((work / "outcome.json").read_text())
    folder = work / "judge"
    try:
        verdict, _ = judge_with_usage(
            inputs_for(scenario),
            done["outcome"],
            reference_for(scenario),
            model=HandoffChatModel(folder=folder),
        )
    except AnswerNeeded as need:
        print(
            json.dumps(
                {
                    "status": "needs_answer",
                    "request": str(folder / "requests" / f"{need.key}.json"),
                    "key": need.key,
                }
            )
        )
        sys.exit(3)
    (work / "judge.json").write_text(json.dumps(verdict, indent=1) + "\n")
    print(json.dumps({"status": "done"}))


if __name__ == "__main__":
    main()
