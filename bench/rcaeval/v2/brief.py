"""Write AgentOps' code-built brief for each case folder, from the frozen version 1 code.

python -m rcaeval.v2.brief --cases DIR --out BRIEFS

For each case folder in DIR this writes BRIEFS/<name>.md (the statistical shortlist with numbered
evidence, exactly as version 1 built it, with real service names) and BRIEFS/check.json (the
services that emit telemetry and the statistics ranking, which the answer check uses). It never
reads a label: the folders carry neutral names and no answer key.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from ..digest import digest
from ..evidence import extract
from ..rank import rank
from ..spans import add_logs, add_traces


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--cases", required=True)
    p.add_argument("--out", required=True)
    a = p.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    check = {}
    for d in sorted(x for x in Path(a.cases).iterdir() if x.is_dir()):
        ev = extract(d)
        add_traces(ev, d)
        add_logs(ev, d)
        text, _, _ = digest(ev)
        # The first line is version 1's hashed case id; the folder name is the id here.
        (out / f"{d.name}.md").write_text(f"case {d.name}\n" + text.split("\n", 1)[1] + "\n")
        check[d.name] = {"services": list(ev.services), "statistics": rank(ev)}
    (out / "check.json").write_text(json.dumps(check, indent=1) + "\n")
    print(f"{len(check)} briefs")


if __name__ == "__main__":
    main()
