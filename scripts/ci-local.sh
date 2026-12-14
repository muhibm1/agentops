#!/bin/zsh
# The whole CI, on this machine: the same checks as .github/workflows/ci.yml,
# which now only runs once a week (Monday) as a second opinion on a clean machine.
#
#   ./scripts/ci-local.sh
#
# It makes .venv with Python 3.11 or newer if there is none, installs the pinned
# requirements, then runs lint, format, types, the tests and their floor. The
# dependency audit asks an online vulnerability database, so it is left to the
# weekly hosted run (scripts/check.sh runs it by hand). On success it records the
# tree it checked in build/ci-local.passed, and the pre-push hook
# (.githooks/pre-push) lets that exact tree through without running everything again.
set -euo pipefail

repo_folder="${0:A:h:h}"
cd "$repo_folder"
mkdir -p build
rm -f build/ci-local.passed
# Read before the checks run, so a commit made meanwhile is never recorded
# as tested. Untracked files count: they are tested but not pushed.
tested_tree=""
[[ -z "$(git status --porcelain)" ]] && tested_tree="$(git rev-parse 'HEAD^{tree}')"

export LANGSMITH_TRACING=false LANGCHAIN_TRACING_V2=false
skipped=()
skip() { echo "SKIPPED ($1): $2"; skipped+=("$2 ($1)"); }

python311=""
for py in python3 python3.14 python3.13 python3.12 python3.11; do
  if command -v "$py" > /dev/null && "$py" -c 'import sys; sys.exit(sys.version_info < (3, 11))'; then
    python311="$py"; break
  fi
done

if [[ -n "$python311" ]]; then
  [[ -d .venv ]] || "$python311" -m venv .venv
  echo "Install pinned requirements"
  .venv/bin/python -m pip install -q -r requirements.txt -r requirements-dev.txt
  min_tests=$(sed -n 's/^  MIN_TESTS: "\([0-9]*\)"$/\1/p' .github/workflows/ci.yml)
  echo "Lint"
  .venv/bin/python -m ruff check .
  echo "Format check"
  .venv/bin/python -m ruff format --check .
  echo "Typecheck"
  .venv/bin/python -m pyright
  echo "Tests"
  .venv/bin/python -m pytest -q --junitxml=build/junit.xml
  echo "Test-count floor"
  .venv/bin/python scripts/check_test_count.py build/junit.xml "$min_tests"
else
  for c in "Lint" "Format check" "Typecheck" "Tests" "Test-count floor"; do skip "needs Python 3.11" "$c"; done
fi
skip "queries an online vulnerability database" "Dependency audit"

# Only a clean tree is recorded.
[[ -n "$tested_tree" ]] && echo "$tested_tree" > build/ci-local.passed
echo "Local CI passed."
echo "Skipped here, covered by the weekly hosted run:"
printf '  %s\n' "${skipped[@]}"
