# Flywheel (kept in this repository)

Flywheel is the regression gate AgentOps runs on every pull request, and the spend ladder every
live model call goes through. It started as a separate project and now lives here, so AgentOps
installs from PyPI and this repository alone.

- Origin: the `src/flywheel` package of Flywheel at commit
  `95340ef71a378ceb15e38a19d6861249cb1fd4f7` (2026-10-25). One edit since: an empty cell in
  its reports reads `n/a`.
- Tests: `tests/vendored_flywheel/`, with the small example agent they run in `quickstart/`.
  Two edits there: the shared builders (its `conftest.py`) are imported from `builders.py`, and
  the example's path.
- Licence: MIT, in `LICENSE` next to this file.
- Installed with AgentOps (`pip install -e .`), which also installs the `flywheel` command.

What AgentOps uses:

| Part | Used by |
|---|---|
| `spend.py`, `langchain_spend.py` | `src/agentops/budget.py` and every live client: the cap, the ledger and replay |
| `cli.py` (`flywheel run`, `close-calls`, `gate`) | the gate in `.github/workflows/flywheel.yml`, through `.github/actions/flywheel/action.yml` |
| `cli.py` (`flywheel score`, `mine`, `promote`) | growing the gate's cases from traced runs (`flywheel/README.md`) |

How to use the gate with AgentOps: [flywheel/README.md](../../flywheel/README.md).
