"""Validate every scenario file in a folder against the scenario format, and against the
runbook: python validate_set.py FOLDER. Prints one line per file and a summary of the mix."""

import sys
from collections import Counter
from pathlib import Path

from agentops.actions.registry import default_registry
from agentops.sources.scenario import load_scenario
from agentops.state import CAUSE_LABELS

folder = Path(sys.argv[1])
registry = default_registry()
outcomes: Counter[str] = Counter()
labels: Counter[str] = Counter()
bad = 0
for path in sorted(folder.glob("*.json")):
    try:
        scenario = load_scenario(path)
    except Exception as error:  # noqa: BLE001
        bad += 1
        print(f"INVALID {path.name}: {str(error)[:600]}")
        continue
    problems = []
    if scenario.id != path.stem:
        problems.append("id differs from the file name")
    if scenario.ground_truth.root_cause not in CAUSE_LABELS:
        problems.append(f"root_cause {scenario.ground_truth.root_cause!r} is not a catalogue label")
    action = scenario.ground_truth.correct_action
    if scenario.expected_outcome != "escalate" and not registry.has(action):
        problems.append(f"correct_action {action!r} is not a runbook action")
    for wrong in scenario.wrong_actions:
        if not registry.has(wrong):
            problems.append(f"wrong action {wrong!r} is not a runbook action")
    if problems:
        bad += 1
        print(f"PROBLEM {path.name}: {'; '.join(problems)}")
    else:
        print(f"ok {path.name}")
    outcomes[scenario.expected_outcome] += 1
    labels[scenario.ground_truth.root_cause] += 1
print(dict(outcomes))
print(dict(labels))
print(f"{bad} files with problems")
