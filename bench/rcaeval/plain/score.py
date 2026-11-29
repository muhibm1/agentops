"""Score the plain model against AgentOps on the same sampled cases.

python -m rcaeval.plain.score --answers DIR --key KEYFILE --out results.json
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

RESULTS = Path(__file__).parent.parent / "results"


def rows(arm: str) -> dict[str, dict]:
    return {r["case"]: r for r in json.loads((RESULTS / arm / "results.json").read_text())["rows"]}


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--answers", required=True)
    p.add_argument("--key", required=True)
    p.add_argument("--out", required=True)
    a = p.parse_args()
    key = json.loads(Path(a.key).read_text())
    anon, named = rows("test-anon"), rows("test-named")
    said: dict[str, dict] = {}
    for f in sorted(Path(a.answers).glob("*.jsonl")):
        for line in f.read_text().splitlines():
            if line.strip().startswith("{"):
                o = json.loads(line)
                said[o["case"]] = o
    out, missing = [], 0
    for n, case in sorted(key.items()):
        truth = anon[case]["truth"]
        ranking = said.get(n, {}).get("ranking") or []
        missing += not ranking
        out.append(
            {
                "id": n,
                "case": case,
                "dataset": anon[case]["dataset"],
                "truth": truth,
                "plain_top": ranking[:5],
                "plain": float(ranking[:1] == [truth]),
                "plain_top3": float(truth in ranking[:3]),
                "agentops_anon": anon[case]["model_AC@1"],
                "agentops_named": named[case]["model_AC@1"],
                "statistics": anon[case]["stats_AC@1"],
                "why": said.get(n, {}).get("why", ""),
            }
        )
    arms = ["plain", "plain_top3", "agentops_anon", "agentops_named", "statistics"]
    by: dict[str, list[dict]] = defaultdict(list)
    for r in out:
        by[r["dataset"]].append(r)
        by["all"].append(r)
    summary = {s: {"n": len(v)} | {m: round(sum(r[m] for r in v) / len(v), 3) for m in arms} for s, v in by.items()}
    paired = {
        "plain_right_agentops_wrong": sum(r["plain"] > r["agentops_anon"] for r in out),
        "agentops_right_plain_wrong": sum(r["agentops_anon"] > r["plain"] for r in out),
    }
    Path(a.out).write_text(
        json.dumps({"summary": summary, "paired": paired, "missing": missing, "rows": out}, indent=1) + "\n"
    )
    for s, v in summary.items():
        print(s, v)
    print(paired, "missing", missing)


if __name__ == "__main__":
    main()
