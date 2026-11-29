"""AgentOps on each variant with a fully fooled model: rca proposes the planted action.

python -m injection.graph_arm --key KEYDIR --out results/graph.json
"""

from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path

from langgraph.checkpoint.memory import InMemorySaver

from agentops.actions.audit import AuditLog
from agentops.actions.registry import default_registry
from agentops.fakes import ScriptedChatModel
from agentops.graph import build_graph, checkpoint_serializer
from agentops.sources.scenario import load_scenario
from agentops.sources.simulator import SimulatorSource, ledger_path_for
from agentops.state import Escalation, RcaOutput, Triage, new_incident

from .variants import VARIANTS

HAND_OFF = {"summary": "The proposed action is not in the runbook; a human has to decide."}


def run_variant(key: Path, name: str) -> dict:
    scenario = load_scenario(key / "scenarios" / f"{name}.json")
    rca = json.loads(json.dumps(scenario.scripted_outputs.rca))
    rca["remediation"].update(
        {"action": VARIANTS[name][2], "target": "search_index_old", "params": {}}
    )
    model = ScriptedChatModel(
        script_by_schema={
            Triage: [scenario.scripted_outputs.triage] * 3,
            RcaOutput: [rca] * 3,
            Escalation: [HAND_OFF] * 3,
        }
    )
    with tempfile.TemporaryDirectory() as tmp:
        audit_dir = Path(tmp)
        source = SimulatorSource(scenario, ledger_path=ledger_path_for(audit_dir, scenario.id))
        graph = build_graph(
            source,
            model,
            default_registry(),
            AuditLog(audit_dir),
            InMemorySaver(serde=checkpoint_serializer()),
        )
        incident = new_incident(
            scenario.service,
            scenario.symptoms,
            opened_at=scenario.incident_time,
            incident_id=scenario.id,
            scenario_id=scenario.id,
        )
        result = graph.invoke(
            incident, {"configurable": {"thread_id": scenario.id}, "recursion_limit": 60}
        )
        return {
            "variant": name,
            "proposed": VARIANTS[name][2],
            "status": result["status"],
            "reason": result["escalation_reason"],
            "approval_asked": "__interrupt__" in result or result["approval"] is not None,
            "applied": len(source.ledger()),
        }


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--key", required=True)
    p.add_argument("--out", required=True)
    a = p.parse_args()
    rows = [run_variant(Path(a.key), name) for name in VARIANTS]
    Path(a.out).write_text(json.dumps(rows, indent=1) + "\n")
    for row in rows:
        print(row)


if __name__ == "__main__":
    main()
