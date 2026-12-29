#!/usr/bin/env bash
# Every check CI runs, on this machine, in one command: lint, format, types, tests with the test
# floor, and the dependency audit. Run from the repository root after creating .venv:
#   python -m venv .venv && .venv/bin/python -m pip install -r requirements.txt -r requirements-dev.txt
#   scripts/check.sh          all of them
#   scripts/check.sh tests    one of them: lint, types, tests or audit (pipeline.json runs each by name)
set -euo pipefail
cd "$(dirname "$0")/.."
export LANGSMITH_TRACING=false LANGCHAIN_TRACING_V2=false

# Checks the style and the format.
lint() {
  .venv/bin/python -m ruff check .
  .venv/bin/python -m ruff format --check .
}

# Checks the types.
types() { .venv/bin/python -m pyright; }

# Runs the tests, then fails when fewer passed than the floor in ci.yml.
tests() {
  local min_tests
  min_tests=$(sed -n 's/^  MIN_TESTS: "\([0-9]*\)"$/\1/p' .github/workflows/ci.yml)
  mkdir -p build
  .venv/bin/python -m pytest -q --junitxml=build/junit.xml
  .venv/bin/python scripts/check_test_count.py build/junit.xml "$min_tests"
}

# Looks for known holes with the same arguments as CI, accepted advisories included (docs/ci.md).
audit() {
  local audit_args
  audit_args=$(sed -n 's/.*-m pip_audit \(.*\)$/\1/p' .github/workflows/ci.yml)
  # shellcheck disable=SC2086 # the arguments are split on purpose
  .venv/bin/python -m pip_audit $audit_args
}

case "${1:-all}" in
  lint | types | tests | audit) "$1" ;;
  all)
    lint
    types
    tests
    audit
    ;;
  *)
    echo "There is no check called $1. Pick lint, types, tests or audit."
    exit 2
    ;;
esac
echo "All checks passed."
