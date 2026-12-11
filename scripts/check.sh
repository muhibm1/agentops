#!/usr/bin/env bash
# Every check CI runs, on this machine, in one command: lint, format, types, tests with the test
# floor, and the dependency audit. Run from the repository root after creating .venv:
#   python -m venv .venv && .venv/bin/python -m pip install -r requirements.txt -r requirements-dev.txt
#   scripts/check.sh
set -euo pipefail
cd "$(dirname "$0")/.."
export LANGSMITH_TRACING=false LANGCHAIN_TRACING_V2=false
min_tests=$(sed -n 's/^  MIN_TESTS: "\([0-9]*\)"$/\1/p' .github/workflows/ci.yml)
junit=$(mktemp)
trap 'rm -f "$junit"' EXIT
.venv/bin/python -m ruff check .
.venv/bin/python -m ruff format --check .
.venv/bin/python -m pyright
.venv/bin/python -m pytest -q --junitxml="$junit"
.venv/bin/python scripts/check_test_count.py "$junit" "$min_tests"
# The audit takes the same arguments as CI, accepted advisories included (docs/ci.md).
audit_args=$(sed -n 's/.*-m pip_audit \(.*\)$/\1/p' .github/workflows/ci.yml)
# shellcheck disable=SC2086 # the arguments are split on purpose
.venv/bin/python -m pip_audit $audit_args
echo "All checks passed."
