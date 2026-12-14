"""E30, E31, E33: the CI workflow, the pre-push hook and Dependabot (R16, R18); increment 3 E5:
the test-count floor (R5); increment 4 N2 and A8: the raised floor and no tracked env file."""

import json
import re
import subprocess
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
WORKFLOW_PATH = REPO_ROOT / ".github" / "workflows" / "ci.yml"
DEPENDABOT_PATH = REPO_ROOT / ".github" / "dependabot.yml"
CI_DOCUMENT_PATH = REPO_ROOT / "docs" / "ci.md"
LANGGRAPH_JSON_PATH = REPO_ROOT / "langgraph.json"
PRE_PUSH_HOOK = ".githooks/pre-push"
LOWEST_ALLOWED_FLOOR = 240
INCREMENT_4_LOWEST_FLOOR = 450
STEP_NAMES = [
    "Create the virtual environment",
    "Install pinned requirements",
    "Lint",
    "Format check",
    "Typecheck",
    "Tests",
    "Test-count floor",
    "Dependency audit",
]
# The sentence in docs/ci.md that states the floor, then the passing count it was computed from.
FLOOR_STATEMENT = re.compile(
    r"`MIN_TESTS` is (?P<floor>\d+) as of increment 4\..*?"
    r"The suite passed (?P<passed>\d+) tests",
    re.DOTALL,
)

GATES_IN_ORDER = [
    "python -m venv .venv",
    "ruff check",
    "ruff format --check",
    "pyright",
    "pytest",
    "--junitxml",
    "check_test_count.py",
    "pip_audit -r requirements.txt",
]
SHA_PINNED_ACTION = re.compile(r"^[\w.-]+/[\w.-]+@[0-9a-f]{40} # v\d")
USES_LINE = re.compile(r"^\s*-?\s*uses:\s*(.+)$")


def load_workflow() -> dict[Any, Any]:
    return yaml.safe_load(WORKFLOW_PATH.read_text(encoding="utf-8"))


def workflow_triggers(workflow: dict[Any, Any]) -> list[str]:
    # pyyaml reads the bare key `on` as the boolean True (YAML 1.1).
    # A list or a mapping of trigger names both yield the names when listed.
    triggers = workflow["on"] if "on" in workflow else workflow[True]
    return list(triggers)


def the_only_job(workflow: dict[Any, Any]) -> dict[str, Any]:
    jobs = workflow["jobs"]
    assert len(jobs) == 1, f"expected one job, found {list(jobs)}"
    return next(iter(jobs.values()))


def gates_missing_or_out_of_order(run_text: str) -> list[str]:
    """Each gate is searched for only after the previous one, so a reordered gate is missing."""
    missing = []
    search_from = 0
    for gate in GATES_IN_ORDER:
        position = run_text.find(gate, search_from)
        if position == -1:
            missing.append(gate)
            continue
        search_from = position + len(gate)
    return missing


def test_workflow_runs_the_gates_in_order_with_a_read_only_token() -> None:
    workflow = load_workflow()

    job = the_only_job(workflow)
    steps = job["steps"]
    run_text = "\n".join(step["run"] for step in steps if "run" in step)
    checkout_steps = [
        step for step in steps if step.get("uses", "").startswith("actions/checkout@")
    ]

    # CI runs locally before each push (.githooks/pre-push); the hosted run is weekly.
    assert set(workflow_triggers(workflow)) == {"schedule", "workflow_dispatch"}
    triggers = workflow["on"] if "on" in workflow else workflow[True]
    assert triggers["schedule"] == [{"cron": "0 9 * * 1"}]
    assert workflow["permissions"] == {"contents": "read"}
    assert job["runs-on"] == "ubuntu-24.04"
    assert not str(job["runs-on"]).endswith("-latest")
    assert len(checkout_steps) == 1
    assert checkout_steps[0]["with"]["persist-credentials"] is False
    assert gates_missing_or_out_of_order(run_text) == []


def test_test_count_floor_is_at_least_240_and_docs_ci_states_the_same_number() -> None:
    workflow = load_workflow()
    floor_text = workflow["env"]["MIN_TESTS"]
    ci_document = CI_DOCUMENT_PATH.read_text(encoding="utf-8")

    floor = int(floor_text)

    assert floor >= LOWEST_ALLOWED_FLOOR
    assert floor % 10 == 0
    assert f"`MIN_TESTS` is {floor} as of increment 4" in ci_document


def largest_multiple_of_ten_at_or_below_90_percent(passed: int) -> int:
    return passed * 9 // 100 * 10


def test_the_floor_was_raised_and_the_job_still_reads_no_secret() -> None:
    workflow = load_workflow()
    raw_text = WORKFLOW_PATH.read_text(encoding="utf-8")
    ci_document = CI_DOCUMENT_PATH.read_text(encoding="utf-8")

    floor = int(workflow["env"]["MIN_TESTS"])
    statement = FLOOR_STATEMENT.search(ci_document)
    step_names = [step["name"] for step in the_only_job(workflow)["steps"] if "name" in step]

    assert floor >= INCREMENT_4_LOWEST_FLOOR
    assert floor % 10 == 0
    assert statement is not None, "docs/ci.md does not state the increment 4 floor and count"
    assert int(statement["floor"]) == floor
    assert largest_multiple_of_ten_at_or_below_90_percent(int(statement["passed"])) == floor
    assert "secrets." not in raw_text
    assert step_names == STEP_NAMES


def test_no_env_file_is_tracked_and_the_dev_server_reads_none() -> None:
    tracked_paths = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "ls-files"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    langgraph_config = json.loads(LANGGRAPH_JSON_PATH.read_text(encoding="utf-8"))

    tracked_env_files = [path for path in tracked_paths if Path(path).name.startswith(".env")]

    assert tracked_paths, "git ls-files listed nothing; the check would prove nothing"
    assert tracked_env_files == []
    assert "env" not in langgraph_config


def test_actions_are_sha_pinned_and_no_secret_is_referenced() -> None:
    raw_text = WORKFLOW_PATH.read_text(encoding="utf-8")

    uses_values = [
        match.group(1).strip()
        for match in (USES_LINE.match(line) for line in raw_text.splitlines())
        if match
    ]
    unpinned = [value for value in uses_values if not SHA_PINNED_ACTION.match(value)]

    assert uses_values, "the workflow uses no actions; the pin check would prove nothing"
    assert unpinned == []
    assert "secrets." not in raw_text
    assert "pull_request_target" not in raw_text


def test_pre_push_hook_is_executable_and_dependabot_covers_both_ecosystems() -> None:
    index_entry = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "ls-files", "-s", PRE_PUSH_HOOK],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    hook_text = (REPO_ROOT / PRE_PUSH_HOOK).read_text(encoding="utf-8")
    dependabot = yaml.safe_load(DEPENDABOT_PATH.read_text(encoding="utf-8"))
    schedule_by_ecosystem = {
        update["package-ecosystem"]: update["schedule"]["interval"]
        for update in dependabot["updates"]
    }

    assert index_entry.startswith("100755 "), f"hook index entry: {index_entry!r}"
    local_ci_text = (REPO_ROOT / "scripts" / "ci-local.sh").read_text(encoding="utf-8")
    assert "scripts/ci-local.sh" in hook_text
    assert "ruff check" in local_ci_text
    assert "pytest" in local_ci_text
    assert local_ci_text.index("ruff check") < local_ci_text.index("pytest")
    assert schedule_by_ecosystem["pip"] == "weekly"
    assert schedule_by_ecosystem["github-actions"] == "weekly"
