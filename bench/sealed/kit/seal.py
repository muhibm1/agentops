"""Write or check sealed.sha256 for a set folder without printing any file content.

    python bench/sealed/kit/seal.py SET_FOLDER write
    python bench/sealed/kit/seal.py SET_FOLDER check

SET_FOLDER holds a sealed/ folder of scenario files. Prints the scenario file names, never what
is in them, so the person scoring can start the runs without reading an incident.
"""

import hashlib
import sys
from pathlib import Path


def main() -> None:
    """Write or check the checksum file and list the scenario file names."""
    folder = Path(sys.argv[1])
    lines = [
        f"{hashlib.sha256(path.read_bytes()).hexdigest()}  sealed/{path.name}"
        for path in sorted((folder / "sealed").glob("*.json"))
    ]
    target = folder / "sealed.sha256"
    if sys.argv[2] == "write":
        target.write_text("\n".join(lines) + "\n")
        print("wrote", len(lines))
    else:
        print("match" if target.read_text().splitlines() == lines else "MISMATCH", len(lines))
    for line in lines:
        print(line.split("/")[-1])


if __name__ == "__main__":
    main()
