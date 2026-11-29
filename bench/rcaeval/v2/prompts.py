"""Write one filled-in prompt per session for one arm.

python -m rcaeval.v2.prompts --arm plain|v2 --work WORK --briefs BRIEFS --out DIR --python PATH

`plain` uses the first comparison's prompt unchanged. `v2` uses this folder's prompt and adds
each case's brief. Answers go to WORK/answers-<arm>/sNN.jsonl.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

HERE = Path(__file__).parent


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--arm", required=True, choices=["plain", "v2"])
    p.add_argument("--work", required=True)
    p.add_argument("--briefs", default="")
    p.add_argument("--out", required=True)
    p.add_argument("--python", required=True)
    a = p.parse_args()
    work, out = Path(a.work), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    answers = work / f"answers-{a.arm}"
    answers.mkdir(exist_ok=True)
    source = HERE / "prompt.md" if a.arm == "v2" else HERE.parent / "plain" / "prompt.md"
    template = source.read_text()
    for i, names in enumerate(json.loads((work / "sessions.json").read_text()), 1):
        s = f"s{i:02d}"
        if a.arm == "v2":
            cases = "\n".join(f"{Path(a.briefs) / (n + '.md')}  {work / 'cases' / n}" for n in names)
        else:
            cases = "\n".join(str(work / "cases" / n) for n in names)
        text = (
            template.replace("{python}", a.python)
            .replace("{scratch}", f"/tmp/{work.name}-{a.arm}-{s}/")
            .replace("{answers}", str(answers / f"{s}.jsonl"))
            .replace("{cases}", cases)
        )
        (out / f"{s}.md").write_text(text)
    print("written")


if __name__ == "__main__":
    main()
