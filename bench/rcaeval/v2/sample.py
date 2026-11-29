"""Draw a fresh sample for the second comparison and copy each case to a neutral folder.

python -m rcaeval.v2.sample --out WORK --key KEYFILE --exclude FIRST_KEYFILE

Reads only case names and slices. Every case in FIRST_KEYFILE (the first comparison's sample,
which was studied to design version 2) is excluded, so no case here has been looked at.
KEYFILE must sit outside WORK, which is the folder the models read.
"""

from __future__ import annotations

import argparse
import json
import random
import subprocess
from collections import defaultdict
from pathlib import Path

from ..plain.sample import FILES, PER_SLICE, RESULTS, URL

SEED = 20261130


def draw(excluded: set[str]) -> dict[str, list[str]]:
    by_slice: dict[str, list[str]] = defaultdict(list)
    for row in json.loads(RESULTS.read_text())["rows"]:
        if row["case"] not in excluded:
            by_slice[row["dataset"]].append(row["case"])
    rnd = random.Random(SEED)
    return {s: rnd.sample(sorted(by_slice[s]), PER_SLICE) for s in sorted(by_slice)}


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--out", required=True)
    p.add_argument("--key", required=True)
    p.add_argument("--exclude", required=True)
    a = p.parse_args()
    out = Path(a.out)
    picked = draw(set(json.loads(Path(a.exclude).read_text()).values()))
    order = [c for s in picked for c in picked[s]]
    random.Random(SEED + 1).shuffle(order)
    key = {f"q{i + 1:02d}": c for i, c in enumerate(order)}
    neutral = {c: n for n, c in key.items()}
    for n, case in key.items():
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
    for s in picked:
        names = sorted(neutral[c] for c in picked[s])
        sessions += [names[0:3], names[3:6], names[6:10]]
    (out / "sessions.json").write_text(json.dumps(sessions, indent=1) + "\n")
    Path(a.key).write_text(json.dumps(key, indent=1) + "\n")
    print(f"{len(key)} cases in {len(sessions)} sessions")


if __name__ == "__main__":
    main()
