"""Draw the plain-model sample and copy each case to a neutral folder.

python -m rcaeval.plain.sample --out WORK --key KEYFILE

Reads only case names and slices from the scored results. KEYFILE (neutral name to case name)
must sit outside WORK, which is the folder the plain model reads.
"""

from __future__ import annotations

import argparse
import json
import random
import subprocess
from collections import defaultdict
from pathlib import Path

SEED = 20261129
PER_SLICE = 10
FILES = ["inject_time.txt", "metrics.parquet", "logs.parquet", "traces.parquet"]
URL = "https://huggingface.co/datasets/phamquiluan/RCAEval/resolve/main/{case}/{file}"
RESULTS = Path(__file__).parent.parent / "results" / "test-anon" / "results.json"


def draw() -> dict[str, list[str]]:
    by_slice: dict[str, list[str]] = defaultdict(list)
    for row in json.loads(RESULTS.read_text())["rows"]:
        by_slice[row["dataset"]].append(row["case"])
    rnd = random.Random(SEED)
    return {s: rnd.sample(sorted(by_slice[s]), PER_SLICE) for s in sorted(by_slice)}


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--out", required=True)
    p.add_argument("--key", required=True)
    a = p.parse_args()
    out = Path(a.out)
    picked = draw()
    order = [c for s in picked for c in picked[s]]
    random.Random(SEED + 1).shuffle(order)
    key = {f"p{i + 1:02d}": c for i, c in enumerate(order)}
    neutral = {c: n for n, c in key.items()}
    for n, case in key.items():
        d = out / "cases" / n
        d.mkdir(parents=True, exist_ok=True)
        for f in FILES:
            if not (d / f).exists():
                # Some cases have no logs; a missing metrics file is an error.
                subprocess.run(
                    ["curl", "-sSfL", "--retry", "4", "-o", str(d / f), URL.format(case=case, file=f)],
                    check=f in FILES[:2],
                )
    sessions = []
    for s in picked:
        names = sorted(neutral[c] for c in picked[s])
        sessions += [names[0:3], names[3:6], names[6:10]]
    (out / "sessions.json").write_text(json.dumps(sessions, indent=1) + "\n")
    Path(a.key).write_text(json.dumps(key, indent=1) + "\n")
    print(f"{len(key)} cases in {len(sessions)} sessions")


if __name__ == "__main__":
    main()
