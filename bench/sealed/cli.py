"""One-command entry point, runnable from any folder:

.venv/bin/python bench/sealed/cli.py run   --system graph|hitl --scenario FILE --work W
.venv/bin/python bench/sealed/cli.py judge --scenario FILE --work W
.venv/bin/python bench/sealed/cli.py check REQUEST_FILE
"""

import os
import sys
from pathlib import Path

# No LangSmith traces for these runs, even where the environment switches tracing on: each run
# is replayed from its start many times while its answers are written.
for variable in ("LANGSMITH_TRACING", "LANGCHAIN_TRACING_V2"):
    os.environ[variable] = "false"

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "check":
        from sealed.check_answer import main as check

        sys.argv = [sys.argv[0], *sys.argv[2:]]
        check()
    else:
        from sealed.drive import main

        main()
