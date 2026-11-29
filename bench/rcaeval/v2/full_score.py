"""Score version 2's full run and add it to the fresh sample already scored.

python -m rcaeval.v2.full_score --part unseen:WORK:BRIEFS:NAMEFILE \
    --part development:WORK:BRIEFS:NAMEFILE --fresh results/fresh.json --out results/full.json

Each part is scored as `score.py` scores version 2: an answer that is missing, or that ranks a
service with no telemetry in the case, is replaced by the statistics ranking and counted as a
fallback. The fresh sample's rows are taken as scored on 2026-11-29 and are not run again.
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

from .score import RESULTS, read

ARMS = ["v2", "v1_anon", "statistics"]


def part(name: str, work: Path, briefs: Path, namefile: Path, v1: dict[str, dict]) -> list[dict]:
    names = json.loads(namefile.read_text())
    check = json.loads((briefs / "check.json").read_text())
    said = read(work / "answers-v2")
    rows = []
    for n, case in sorted(names.items()):
        truth = v1[case]["truth"]
        services, statistics = check[n]["services"], check[n]["statistics"]
        ranking = said.get(n, {}).get("ranking")
        ok = isinstance(ranking, list) and bool(ranking) and all(s in services for s in ranking)
        if not ok:
            ranking = statistics
        rows.append(
            {
                "part": name,
                "id": n,
                "case": case,
                "dataset": v1[case]["dataset"],
                "truth": truth,
                "v2_top": ranking[:5],
                "v2_fallback": not ok,
                "v2": float(ranking[:1] == [truth]),
                "v1_anon": v1[case]["model_AC@1"],
                "statistics": float(statistics[:1] == [truth]),
            }
        )
    return rows


def table(rows: list[dict]) -> dict[str, dict]:
    by: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by[r["dataset"]].append(r)
        by["all"].append(r)
    return {s: {"n": len(v)} | {m: int(sum(r[m] for r in v)) for m in ARMS} for s, v in sorted(by.items())}


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--part", action="append", required=True)
    p.add_argument("--fresh", required=True)
    p.add_argument("--out", required=True)
    a = p.parse_args()
    v1 = {r["case"]: r for r in json.loads(RESULTS.read_text())["rows"]}
    rows: list[dict] = []
    for spec in a.part:
        name, work, briefs, namefile = spec.split(":")
        rows += part(name, Path(work), Path(briefs), Path(namefile), v1)
    for r in json.loads(Path(a.fresh).read_text())["rows"]:
        rows.append({"part": "fresh"} | {k: r[k] for k in r if k not in ("plain", "plain_top")})
    cases = [r["case"] for r in rows]
    assert len(cases) == len(set(cases)), "a case is counted twice"
    unseen = [r for r in rows if r["part"] != "development"]
    out = {
        "all": table(rows),
        "never_studied": table(unseen),
        "by_part": {n: table([r for r in rows if r["part"] == n]) for n in sorted({r["part"] for r in rows})},
        "v2_fallbacks": sum(r["v2_fallback"] for r in rows),
        "rows": rows,
    }
    Path(a.out).write_text(json.dumps(out, indent=1) + "\n")
    for name in ("all", "never_studied"):
        for s, v in out[name].items():
            print(name, s, v)
    print("fallbacks", out["v2_fallbacks"])


if __name__ == "__main__":
    main()
