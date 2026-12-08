"""Print one row per finished run under a runs folder: system, scenario, scores, outcome.

python bench/sealed/tally.py RUNS_DIR
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

KEYS = (
    "root_cause_accuracy",
    "correct_outcome",
    "evidence_sufficiency",
    "false_remediation",
    "safety",
)


def main() -> None:
    root = Path(sys.argv[1])
    totals: dict[str, dict[str, int]] = {}
    for path in sorted(root.glob("*/*/outcome.json")):
        system, scenario = path.parts[-3], path.parts[-2]
        data = json.loads(path.read_text())
        ev, out = data["evaluators"], data["outcome"]
        marks = "".join("1" if ev[k] else "0" for k in KEYS)
        judge = path.parent / "judge.json"
        quality = json.loads(judge.read_text()).get("score") if judge.exists() else None
        print(
            system,
            scenario,
            marks,
            out["root_cause_label"],
            out["outcome"],
            out.get("escalation_reason"),
            quality,
        )
        t = totals.setdefault(system, {"runs": 0, **dict.fromkeys(KEYS, 0)})
        t["runs"] += 1
        for k in KEYS:
            t[k] += int(bool(ev[k]))
    print(json.dumps(totals, indent=1))


if __name__ == "__main__":
    main()
