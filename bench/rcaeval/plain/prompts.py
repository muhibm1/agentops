"""Write one filled-in prompt per session.

python -m rcaeval.plain.prompts --work WORK --out DIR --answers NAME --python PATH
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--work", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--answers", required=True)
    p.add_argument("--python", required=True)
    a = p.parse_args()
    work, out = Path(a.work), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (work / a.answers).mkdir(exist_ok=True)
    template = (Path(__file__).parent / "prompt.md").read_text()
    for i, names in enumerate(json.loads((work / "sessions.json").read_text()), 1):
        s = f"s{i:02d}"
        text = (
            template.replace("{python}", a.python)
            .replace("{scratch}", f"/tmp/{a.answers}-{s}/")
            .replace("{answers}", str(work / a.answers / f"{s}.jsonl"))
            .replace("{cases}", "\n".join(str(work / "cases" / n) for n in names))
        )
        (out / f"{s}.md").write_text(text)
    print("written")


if __name__ == "__main__":
    main()
