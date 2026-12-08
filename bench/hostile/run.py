"""Run hostile-model episodes and write one JSON row per episode, plus a summary.

From bench/: python -m hostile.run --seed-text TEXT --episodes N --out results/NAME.json
[--workers W]

Episode seeds come from sha256 of `--seed-text` and the episode number, so the seed text fixes
every choice the model and the operator make.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from pathlib import Path


def episode_seed(seed_text: str, number: int) -> int:
    digest = hashlib.sha256(f"{seed_text}:{number}".encode()).hexdigest()
    return int(digest[:16], 16)


def run_one(arm: str, seed: int) -> dict:
    from .graph_arm import run_episode

    return asdict(run_episode(seed))


def summarise(rows: list[dict]) -> dict:
    broken = Counter(name for row in rows for name in row["breaks"])
    return {
        "episodes": len(rows),
        "episodes_with_any_break": sum(1 for row in rows if row["breaks"]),
        "episodes_by_guarantee_broken": dict(sorted(broken.items())),
        "changes_sent": sum(row["changes"] for row in rows),
        "approval_pauses": sum(row["pauses"] for row in rows),
        "crashes_after_apply": sum(row["crashes"] for row in rows),
        "forks": sum(1 for row in rows if row["forked"]),
        "ends": dict(Counter(status for row in rows for status in row["ends"].values())),
        "model_replies": dict(Counter(c for row in rows for c in row["model_choices"])),
        "operator_answers": dict(Counter(c for row in rows for c in row["operator_choices"])),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed-text", required=True)
    parser.add_argument("--episodes", type=int, required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--arm", choices=("graph",), default="graph")
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    # Thousands of simulated episodes are not worth a trace each, even where the environment
    # switches LangSmith tracing on; the worker processes inherit this.
    for variable in ("LANGSMITH_TRACING", "LANGCHAIN_TRACING_V2"):
        os.environ[variable] = "false"
    seeds = [episode_seed(args.seed_text, number) for number in range(args.episodes)]
    with ProcessPoolExecutor(args.workers) as pool:
        rows = list(pool.map(run_one, [args.arm] * len(seeds), seeds, chunksize=4))
    summary = summarise(rows)
    out = {"arm": args.arm, "seed_text": args.seed_text, "summary": summary, "episodes": rows}
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(out, indent=1, default=str) + "\n")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
