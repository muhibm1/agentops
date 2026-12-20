"""Copy sealed scenario files to neutral names so no command line carries a hint of the cause.

    python bench/sealed/kit/neutral.py SET_FOLDER/sealed OUT_FOLDER

s01_payroll_cert_expiry.json becomes OUT_FOLDER/s01.json. Prints only the count.
"""

import shutil
import sys
from pathlib import Path


def main() -> None:
    """Copy every sealed file to its neutral name and print how many were copied."""
    source, dest = Path(sys.argv[1]), Path(sys.argv[2])
    dest.mkdir(parents=True, exist_ok=True)
    for path in sorted(source.glob("*.json")):
        shutil.copyfile(path, dest / f"{path.name[:3]}.json")
    print(len(list(dest.glob("*.json"))))


if __name__ == "__main__":
    main()
