"""Copy every test case not yet scored by version 2 to a neutral folder, for the full run.

python -m rcaeval.v2.full_sample --out WORK --names NAMEFILE --exclude FILE1 --exclude FILE2

Reads only case names and slices. Cases in the excluded name files (the first comparison's
sample and the fresh sample) are left out. NAMEFILE (neutral name to case name) must sit
outside WORK, which is the folder the model reads. Sessions hold three or four cases from one
slice.
"""

from __future__ import annotations

import argparse
import json
import random
import subprocess
from collections import defaultdict
from pathlib import Path

from ..plain.sample import FILES, RESULTS, URL

SEED = 20261201


def groups(names: list[str]) -> list[list[str]]:
    k = -(-len(names) // 4)
    small, extra = divmod(len(names), k)
    out, i = [], 0
    for g in range(k):
        size = small + (g >= k - extra)
        out.append(names[i : i + size])
        i += size
    return out


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--out", required=True)
    p.add_argument("--names", required=True)
    p.add_argument("--exclude", action="append", default=[])
    a = p.parse_args()
    out = Path(a.out)
    excluded = {c for f in a.exclude for c in json.loads(Path(f).read_text()).values()}
    by_slice: dict[str, list[str]] = defaultdict(list)
    for row in json.loads(RESULTS.read_text())["rows"]:
        if row["case"] not in excluded:
            by_slice[row["dataset"]].append(row["case"])
    order = sorted(c for s in by_slice for c in by_slice[s])
    random.Random(SEED).shuffle(order)
    names = {f"r{i + 1:03d}": c for i, c in enumerate(order)}
    neutral = {c: n for n, c in names.items()}
    for n, case in names.items():
        d = out / "cases" / n
        d.mkdir(parents=True, exist_ok=True)
        for f in FILES:
            if not (d / f).exists():
                # Some cases have no logs or traces; a missing metrics file is an error.
                subprocess.run(
                    ["curl", "-sSfL", "--retry", "4", "-o", str(d / f), URL.format(case=case, file=f)],
                    check=f in FILES[:2],
                )
    sessions = []
    for s in sorted(by_slice):
        sessions += groups(sorted(neutral[c] for c in by_slice[s]))
    (out / "sessions.json").write_text(json.dumps(sessions, indent=1) + "\n")
    Path(a.names).write_text(json.dumps(names, indent=1) + "\n")
    print(f"{len(names)} cases in {len(sessions)} sessions")


if __name__ == "__main__":
    main()
