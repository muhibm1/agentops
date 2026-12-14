#!/bin/sh
# The whole CI, on this machine: the same checks as .github/workflows/ci.yml,
# which now only runs once a week (Monday) as a second opinion on a clean machine.
#
#   sh scripts/ci-local.sh
#
# It makes .venv with Python 3.11 or newer if there is none, installs the pinned
# requirements, then runs lint, format, types, the tests and their floor, and the
# dependency audit (it reads a public advisory database). POSIX sh, so it also
# runs from Git Bash on Windows. On success it records the tree it checked in
# build/ci-local.passed, and the pre-push hook (.githooks/pre-push) lets that
# exact tree through without running everything again.
set -eu

cd "$(dirname "$0")/.."
mkdir -p build
rm -f build/ci-local.passed
# Read before the checks run, so a commit made meanwhile is never recorded
# as tested. Untracked files count: they are tested but not pushed.
tested_tree=""
if [ -z "$(git status --porcelain)" ]; then tested_tree="$(git rev-parse 'HEAD^{tree}')"; fi

export LANGSMITH_TRACING=false LANGCHAIN_TRACING_V2=false

if [ ! -d .venv ]; then
  python311=""
  for py in python3 python python3.14 python3.13 python3.12 python3.11; do
    if command -v "$py" > /dev/null 2>&1 && "$py" -c 'import sys; sys.exit(sys.version_info < (3, 11))'; then
      python311="$py"
      break
    fi
  done
  if [ -z "$python311" ]; then
    echo "SKIPPED (needs Python 3.11): every check"
    echo "Skipped here, covered by the weekly hosted run: every check (needs Python 3.11)"
    exit 0
  fi
  "$python311" -m venv .venv
fi
if [ -x .venv/Scripts/python.exe ]; then python=.venv/Scripts/python.exe; else python=.venv/bin/python; fi

echo "Install pinned requirements"
"$python" -m pip install -q -r requirements.txt -r requirements-dev.txt
min_tests=$(sed -n 's/^  MIN_TESTS: "\([0-9]*\)"$/\1/p' .github/workflows/ci.yml)
echo "Lint"
"$python" -m ruff check .
echo "Format check"
"$python" -m ruff format --check .
echo "Typecheck"
"$python" -m pyright
echo "Tests"
"$python" -m pytest -q --junitxml=build/junit.xml
echo "Test-count floor"
"$python" scripts/check_test_count.py build/junit.xml "$min_tests"
echo "Dependency audit"
# The same arguments as CI, accepted advisories included (docs/ci.md).
audit_args=$(sed -n 's/.*-m pip_audit \(.*\)$/\1/p' .github/workflows/ci.yml)
# shellcheck disable=SC2086 # the arguments are split on purpose
"$python" -m pip_audit $audit_args

# Only a clean tree is recorded.
if [ -n "$tested_tree" ]; then echo "$tested_tree" > build/ci-local.passed; fi
echo "Local CI passed."
