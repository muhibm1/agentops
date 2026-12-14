"""E2: every requirement is an exact pin carrying its licence as a comment (R2).

Every requirement comes from PyPI. Flywheel, the one package that came from a git repository,
is kept in this repository (src/flywheel), so nothing installs from a version-control URL.
"""

import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
EXACT_PIN_WITH_LICENCE = re.compile(r"^[A-Za-z0-9_.\[\]-]+==\d+(\.\d+)+\s+# \S.*$")
FULL_COMMIT = "0123456789abcdef0123456789abcdef01234567"
EDITABLE_SELF_INSTALL = "-e ."


def is_exact_pin(line: str) -> bool:
    return bool(EXACT_PIN_WITH_LICENCE.match(line))


def requirement_lines(file_name: str) -> list[str]:
    text = (REPO_ROOT / file_name).read_text(encoding="utf-8")
    lines = [line.strip() for line in text.splitlines()]
    return [line for line in lines if line and not line.startswith("#")]


@pytest.mark.parametrize("file_name", ["requirements.txt", "requirements-dev.txt"])
def test_every_requirement_is_an_exact_pin_with_a_licence(file_name: str) -> None:
    lines = requirement_lines(file_name)

    unpinned = [
        line
        for line in lines
        if not is_exact_pin(line)
        and not (file_name == "requirements-dev.txt" and line == EDITABLE_SELF_INSTALL)
    ]

    assert lines, f"{file_name} lists no requirements"
    assert unpinned == []


@pytest.mark.parametrize(
    "line",
    [
        "some-tool @ git+https://github.com/example/some-tool@main  # MIT",
        "some-tool @ git+https://github.com/example/some-tool@v0.1.0  # MIT",
        "some-tool @ git+https://github.com/example/some-tool@0123456  # MIT",
        "some-tool @ git+https://github.com/example/some-tool  # MIT",
        f"some-tool @ git+https://github.com/example/some-tool@{FULL_COMMIT}  # MIT",
        f"some-tool @ https://example.com/some-tool-{FULL_COMMIT}.tar.gz  # MIT",
        "some-tool>=0.1  # MIT",
        "langchain==1.4.3",
    ],
)
def test_a_pin_that_can_move_names_no_licence_or_is_not_on_pypi_is_refused(line: str) -> None:
    """A branch, a tag, a commit (short or full), a file URL, a range or a missing licence is
    not an exact PyPI pin."""
    assert not is_exact_pin(line)


def test_a_version_with_its_licence_is_an_exact_pin() -> None:
    assert is_exact_pin("langchain==1.4.3  # MIT")


@pytest.mark.parametrize("file_name", ["requirements.txt", "requirements-dev.txt"])
def test_no_requirement_installs_from_a_url(file_name: str) -> None:
    """Installation needs PyPI and this repository only."""
    lines = requirement_lines(file_name)

    assert [line for line in lines if " @ " in line or "://" in line] == []


def test_flywheel_is_kept_in_this_repository_with_its_licence_and_command() -> None:
    """The spend ladder (src/agentops/budget.py) and the gate come from src/flywheel."""
    pyproject = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")

    assert (REPO_ROOT / "src" / "flywheel" / "spend.py").is_file()
    assert (
        (REPO_ROOT / "src" / "flywheel" / "LICENSE")
        .read_text(encoding="utf-8")
        .startswith("MIT License")
    )
    assert 'flywheel = "flywheel.cli:main"' in pyproject


def test_the_flywheel_gate_runs_the_local_action() -> None:
    """The gate runs from this repository, never from another repository's action."""
    workflow = (REPO_ROOT / ".github" / "workflows" / "flywheel.yml").read_text(encoding="utf-8")
    action = REPO_ROOT / ".github" / "actions" / "flywheel" / "action.yml"

    assert "uses: ./.github/actions/flywheel\n" in workflow
    assert "muhibm1/flywheel" not in workflow
    assert "muhibm1/flywheel" not in action.read_text(encoding="utf-8")


def test_dev_requirements_install_the_package_itself() -> None:
    lines = requirement_lines("requirements-dev.txt")

    assert lines[-1] == EDITABLE_SELF_INSTALL


@pytest.mark.parametrize(
    "pin",
    [
        "langgraph-checkpoint-sqlite==3.1.1  # MIT",
        "aiosqlite==0.22.1  # MIT",
        "sqlite-vec==0.1.9  # MIT or Apache-2.0",
        "pyyaml==6.0.3  # MIT",
    ],
)
def test_runtime_requirements_pin_the_checkpointer_and_the_runbook_parser(pin: str) -> None:
    lines = requirement_lines("requirements.txt")

    assert pin in lines


def test_pyyaml_is_a_runtime_requirement_only() -> None:
    dev_lines = requirement_lines("requirements-dev.txt")

    assert not any(line.startswith("pyyaml==") for line in dev_lines)


def test_runtime_requirements_pin_langchain() -> None:
    lines = requirement_lines("requirements.txt")

    assert "langchain==1.4.3  # MIT" in lines


# E42 (R18): the dev server CLI is a development tool only, pinned with its licence.
def test_dev_requirements_pin_the_langgraph_cli() -> None:
    dev_lines = requirement_lines("requirements-dev.txt")
    runtime_lines = requirement_lines("requirements.txt")

    assert "langgraph-cli[inmem]==0.4.32  # MIT" in dev_lines
    assert not any(line.startswith("langgraph-cli") for line in runtime_lines)


def test_langsmith_is_a_runtime_requirement() -> None:
    lines = requirement_lines("requirements.txt")

    assert "langsmith==0.14.2  # MIT" in lines


@pytest.mark.parametrize(
    "pin",
    [
        "langgraph-api==0.15.1  # Elastic-2.0",
        "langgraph-runtime-inmem==0.35.1  # Elastic-2.0",
    ],
)
def test_the_dev_server_packages_are_pinned_with_their_licence(pin: str) -> None:
    dev_lines = requirement_lines("requirements-dev.txt")
    runtime_lines = requirement_lines("requirements.txt")

    assert pin in dev_lines
    assert pin not in runtime_lines


def test_runtime_requirements_pin_the_live_model_client() -> None:
    """E30: both live-client packages pinned exactly with their licence."""
    lines = (REPO_ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()

    assert "langchain-anthropic==1.7.5  # MIT" in lines
    assert "anthropic==1.12.1  # MIT" in lines
