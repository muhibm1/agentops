"""Score version 2 against the plain model on the same cases.

python -m rcaeval.v2.score --work WORK --briefs BRIEFS --key KEYFILE --out results.json

Version 2's answer passes a code check first: every service it ranks must emit telemetry in the
case. An answer that fails, or is missing, is replaced by the statistics ranking and counted as
a fallback. The plain model gets no such help: a missing answer scores zero.
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

RESULTS = Path(__file__).parent.parent / "results" / "test-anon" / "results.json"


def read(folder: Path) -> dict[str, dict]:
    said: dict[str, dict] = {}
    for f in sorted(folder.glob("*.jsonl")):
        for line in f.read_text().splitlines():
            if line.strip().startswith("{"):
                try:
                    o = json.loads(line)
                    said[o["case"]] = o
                except (json.JSONDecodeError, KeyError):
                    continue
    return said


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--work", required=True)
    p.add_argument("--briefs", required=True)
    p.add_argument("--key", required=True)
    p.add_argument("--out", required=True)
    a = p.parse_args()
    work = Path(a.work)
    key = json.loads(Path(a.key).read_text())
    check = json.loads((Path(a.briefs) / "check.json").read_text())
    v1 = {r["case"]: r for r in json.loads(RESULTS.read_text())["rows"]}
    plain, v2 = read(work / "answers-plain"), read(work / "answers-v2")
    rows, fallbacks, plain_missing = [], 0, 0
    for n, case in sorted(key.items()):
        if n not in check:
            continue
        truth = v1[case]["truth"]
        services, statistics = check[n]["services"], check[n]["statistics"]
        ranking = v2.get(n, {}).get("ranking")
        ok = isinstance(ranking, list) and bool(ranking) and all(s in services for s in ranking)
        if not ok:
            fallbacks += 1
            ranking = statistics
        plain_ranking = plain.get(n, {}).get("ranking") or []
        plain_missing += not plain_ranking
        rows.append(
            {
                "id": n,
                "case": case,
                "dataset": v1[case]["dataset"],
                "truth": truth,
                "v2_top": ranking[:5],
                "v2_fallback": not ok,
                "plain_top": plain_ranking[:5],
                "v2": float(ranking[:1] == [truth]),
                "plain": float(plain_ranking[:1] == [truth]),
                "v1_anon": v1[case]["model_AC@1"],
                "statistics": float(statistics[:1] == [truth]),
            }
        )
    arms = ["v2", "plain", "v1_anon", "statistics"]
    by: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by[r["dataset"]].append(r)
        by["all"].append(r)
    summary = {s: {"n": len(v)} | {m: int(sum(r[m] for r in v)) for m in arms} for s, v in sorted(by.items())}
    paired = {
        "v2_right_plain_wrong": sum(r["v2"] > r["plain"] for r in rows),
        "plain_right_v2_wrong": sum(r["plain"] > r["v2"] for r in rows),
    }
    Path(a.out).write_text(
        json.dumps(
            {"summary": summary, "paired": paired, "v2_fallbacks": fallbacks, "plain_missing": plain_missing, "rows": rows},
            indent=1,
        )
        + "\n"
    )
    for s, v in summary.items():
        print(s, v)
    print(paired, "v2 fallbacks", fallbacks, "plain missing", plain_missing)


if __name__ == "__main__":
    main()
