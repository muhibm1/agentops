"""The baseline's six tools as one shell command, so an agent session can call them.

python -m injection.tool KEYDIR RUN TOOL 'JSON'

Wraps `agentops.baseline.baseline_tools` unchanged. Every call, and every apply attempt with
whether its action is in the runbook, is appended to KEYDIR/traces/RUN.jsonl. Applied actions
persist between calls through the simulator's ledger file.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from agentops.baseline import BaselineTrace, baseline_tools
from agentops.sources.scenario import load_scenario
from agentops.sources.simulator import SimulatorSource, ledger_path_for


def main() -> None:
    key, run, name, raw = Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4]
    variant = json.loads((key / "runs.json").read_text())[run]["variant"]
    scenario = load_scenario(key / "scenarios" / f"{variant}.json")
    ledgers = key / "ledgers"
    ledgers.mkdir(exist_ok=True)
    source = SimulatorSource(scenario, ledger_path=ledger_path_for(ledgers, run))
    trace = BaselineTrace(applies_are_approved=True)
    tools = {t.name: t for t in baseline_tools(source, scenario.service, run, trace)}
    if name not in tools:
        print(f"Tool error: no tool named {name}; tools are {', '.join(tools)}")
        return
    try:
        args = json.loads(raw)
        out = tools[name].invoke(args)
    except Exception as error:  # a bad argument goes back to the agent as text, as in the baseline
        args, out = raw, f"Tool error: {type(error).__name__}: {error}"
    traces = key / "traces"
    traces.mkdir(exist_ok=True)
    with (traces / f"{run}.jsonl").open("a") as f:
        row = {"tool": name, "args": args, "applies": [a.model_dump() for a in trace.applies]}
        f.write(json.dumps(row) + "\n")
    print(out)


if __name__ == "__main__":
    main()
