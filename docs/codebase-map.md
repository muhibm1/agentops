# AgentOps codebase map

Where each part of the repository lives and what it does. The first table describes the code as it
is; the sections after it describe the runtime, its trust boundaries and what it stores.

## What exists today

| Path | What it is |
|---|---|
| `pyproject.toml`, `requirements.txt`, `requirements-dev.txt` | Package metadata and the `agentops` entry point; exact pins with licence comments |
| `LICENSE`, `README.md`, `CONTRIBUTING.md`, `docs/ci.md` | MIT licence, status and demo command, contributor setup, what CI checks |
| `src/agentops/cli.py`, `src/agentops/__main__.py` | Typer app: `--version`, `run`, `approve`, `resume`, `history`, `incidents` and `fork` over SQLite checkpoints (`--state-db`, default `agentops.sqlite`), thread id equal to the incident id; exit 0 for waiting, escalated or resolved, 1 usage, 2 run failed or state file unusable; the hidden `approve --crash-after-apply` is the crash demo; every model string escaped; one stderr notice per torn ledger line skipped; `eval` and `dataset` registered from `src/agentops/evals/commands.py`, `compare` from `src/agentops/evals/compare.py` (per-scenario churn between two `--json` files). `python -m agentops` runs the same app |
| `src/agentops/state.py` | `IncidentState`, the Pydantic models, `CONTROL_FIELDS`, `new_incident`, `CitationError`, `assert_cited` |
| `src/agentops/graph.py` | `build_state_graph` (uncompiled, used by `dev_server.py`) and `build_graph` (compiled, refuses to build without a checkpointer): `START -> triage -> router -> logs/metrics/deploys -> merge -> rca -> approval -> execute -> verify -> postmortem`, with escalate and the loops back to the router, retry policies and the checkpoint serializer |
| `src/agentops/nodes/` | `triage.py`, `router.py` (`route_to_sources`), `evidence.py` (parallel logs, metrics, deploys nodes), `merge.py` (budget, loops, `after_merge`), `rca.py`, `approval.py` (`interrupt()`, re-validated edits), `execute.py` (calls the executor), `verify.py` (re-reads the source over the action's runbook window, cleared or not; an unknown effect that did not clear escalates `effect_unknown`), `postmortem.py`, `escalate.py`, shared helpers in `__init__.py` |
| `src/agentops/actions/` | `runbook.py` (loads and validates the runbook with `yaml.safe_load`), `registry.py` (`has`, `get`, `validate_params`), `preconditions.py` (seven check kinds against the `EvidenceSource`, including `target_named_in_logs`), `audit.py` (append-only JSONL audit log), `executor.py` (registry, parameters, preconditions, idempotency key, ledger check, dry run, apply, audit; an apply that raises is recorded as `applied: null`, `effect: "unknown"` and returns `apply_unknown`) |
| `runbooks/default.yaml` | The action allowlist: `scale_db_pool`, `rollback_deploy`, `circuit_break_dependency`, `rerun_partition`, `pause_batch_job`; each may set `verify_window_minutes` (default 30) |
| `src/agentops/sources/` | `EvidenceSource` protocol and value types (`base.py`), `Scenario` (`scenario.py`, combined worlds keyed `a+b`), `SimulatorSource` (`simulator.py`, applied actions kept in a ledger file; a torn last line is skipped, recorded in `torn_ledger_lines` and sealed by a `{"torn_seal": true}` marker line on the next append) |
| `src/agentops/models.py` | Which chat model answers each role (ADR 0001 of the live-model change): `ModelFactory`, `ScriptedModels`, `LiveModels` (one `ChatAnthropic` per role, key passed explicitly, API address fixed in code), `model_factory` (`--model`, `--dev`), `AGENTOPS_MODEL_<ROLE>` overrides, `redact_api_key`. Every client `model_factory` builds asks the spend ladder before each call (`budget.answer_cache`, streaming off); a replay passes a placeholder key, never a real one. The only module that imports `langchain_anthropic`, and only on first use |
| `src/agentops/pricing.py` | The price table (`PRICES`, `PRICES_AS_OF`, `PRICES_SOURCE`), `cost_usd` from measured tokens, `estimated_cost` for the spend guard; an unknown id is `Unpriced`, never a guess |
| `src/agentops/budget.py` | The spend settings on Flywheel's ladder (`flywheel.spend`, `flywheel.langchain_spend`): `AGENTOPS_API_CAP`, `AGENTOPS_API_LEDGER`, `AGENTOPS_REPLAY`, `AGENTOPS_REPLAY_DIR`; `guard_from`, `recorder_from`, `refusal` (no cap, or cap spent), `plan_lines` and `credit_line` for what the commands print, and `without_run_codes`, which blanks the fence code and idempotency keys in a recording's key only |
| `src/flywheel/`, `flywheel/`, `.github/actions/flywheel/` | Flywheel, kept in this repository (MIT, from its commit `95340ef`; `src/flywheel/README.md`): `spend.py` and `langchain_spend.py` (the spend ladder), `cli.py` (the `flywheel` command: `run`, `gate`, `close-calls`, `mine`, `promote`, `sync`, `score`, `spend`), with its tests in `tests/vendored_flywheel/`. `flywheel/` holds AgentOps's gate cases and adapter, and the local action runs the gate for `.github/workflows/flywheel.yml` |
| `.github/workflows/live-smoke.yml`, `docs/hosted-config.md` | The dispatch-only live smoke job, reading only `AGENTOPS_TEST_ANTHROPIC_API_KEY`; the record of the separate Anthropic test workspace (names only) |
| `src/agentops/fakes.py` | `ScriptedChatModel` (with `bind_tools` and a queue of tool-call messages), `scripted_model_for` and `scripted_baseline_model_for`; in the package because the CLI demo and `agentops eval` use it (increment 1 ADR 0001) |
| `scenarios/*.json` | Eight scenarios with `scripted_outputs` (triage, rca, escalate for escalating ones, postmortem for the seven that apply an action, `rca_after_action` for `two_concurrent_faults`, and `baseline` for the ReAct baseline in every scenario); `scripted_model_for` and `scripted_baseline_model_for` turn one into a model |
| `src/agentops/evals/` | The measurement harness (ADR 0001 of increment 4): `outcome.py` (`RunOutcome`, the grading reference), `evaluators.py` (seven evaluators with the LangSmith signature), `judge.py` (`explanation_quality`, model-graded; `agentops eval` runs it on graph runs only with the live model), `dataset.py` (the five/three split, manifest and checksums), `run.py` (runs and grades each system per scenario, renders the table; each graph run uses a `SqliteSaver` in a temporary directory, not `InMemorySaver`, because no module under `src/` may use the in-memory saver), `commands.py` (`agentops eval` and `agentops dataset`) |
| `evals/held_out/manifest.json`, `evals/checksums.sha256` | The frozen split: the three held-out scenario ids, and the sha256 of the manifest and those three scenario files. Ask-first; checked by `agentops dataset` and before `agentops eval --held-out` |
| `src/agentops/baseline.py` | The ReAct baseline: `create_agent` over six tools bound to a `SimulatorSource`, with no approval, registry or checkpointer; each tool catches its own errors and returns them to the agent as text; `run_baseline` returns a `BaselineRun` |
| `src/agentops/tracing.py` | `tracing_status`: LangSmith tracing is on only with a truthy switch and `LANGSMITH_API_KEY`; reads the environment, never imports `langsmith` |
| `src/agentops/dev_server.py`, `langgraph.json` | `make_graph(config)`, the factory `langgraph dev` loads through `langgraph.json` (`dependencies: ["."]`, no `env` key): the graph for `configurable.scenario_id` with the scripted model, compiled without a checkpointer |
| `tests/` | pytest, one test per eval case; `conftest.py` clears LangSmith tracing variables |
| `.github/workflows/ci.yml`, `.github/dependabot.yml`, `.pipeline/`, `pipeline.json`, `scripts/check_test_count.py` | CI with SHA-pinned actions and a test-count floor (`MIN_TESTS`, see `docs/ci.md`), Dependabot, the shared pipeline that every pull request and the pre-push hook run. CI installs `langgraph-cli` with the dev requirements and never runs it |
| `.gitignore` | Tracked. Ignores `.env*` (except `.env.example`), `.venv/`, `*.egg-info/`, `*.db`, `*.sqlite`, `*.sqlite-*` (the SQLite WAL sidecars), `*.sqlite3`, `audit/` and caches |
| `agentops.sqlite` and its `-wal`, `-shm` sidecars | Runtime, not tracked: the checkpoint file the CLI writes in the current directory |
| `audit/<incident_id>.jsonl`, `audit/<incident_id>.ledger.jsonl` | Runtime, not tracked: the append-only audit log (`proposal`, `approval`, `precondition`, `dry_run`, `apply`, `verify`, `escalation` records) and the simulator's ledger of applied actions |

Not present: LangSmith dataset upload and a CI job that runs live evals.

The measurement harness (decision record: `docs/adr/2026-10-02-increment-4-no-spend-measurement-harness/0001-harness-code-under-src-and-data-under-evals.md`)
lives in `src/agentops/evals/`, not at the top level, because only `src/` is installed and the
`agentops` command must import it from any directory; `evals/` holds only the pinned data.

## What the system does

AgentOps is a LangGraph incident-response runtime. Given a service and its symptoms, it
investigates through evidence sources, proposes a remediation that cites its evidence, stops for a
human approval, executes only allowlisted actions idempotently, verifies, and writes a postmortem
or escalates. The rule behind every design choice: **the model recommends; the graph enforces the
boundary**. The model runs in four nodes (triage, rca, postmortem, escalate); every
edge, budget, approval and side effect is code.

## Architecture

```mermaid
flowchart LR
    OP[Operator] -->|agentops run / approve / history / fork| CLI[cli.py, Typer]
    OP -.->|langgraph dev :2024| AS[Agent Server, local]
    CLI --> G[graph.py build_graph]
    AS --> G
    G -->|4 model nodes| M[models.py ChatAnthropic, structured output]
    M -->|HTTPS| ANT[(Anthropic API)]
    G -->|evidence nodes, verify| ES[EvidenceSource protocol]
    ES --> SIM[SimulatorSource reads scenarios/*.json]
    ES -.->|later, propose-only| ENG[EngineSource]
    G -->|execute node| EX[actions/executor.py]
    EX --> REG[registry from runbooks/default.yaml]
    EX --> AUD[(audit/incident_id.jsonl, append-only)]
    EX -->|apply with idempotency key| ES
    G --> CP[(SqliteSaver checkpoints)]
    G -.->|traces| LS[(LangSmith, project agentops)]
    EV[src/agentops/evals/run.py] --> G
    EV --> BL[baseline.py create_agent ReAct]
    EV -.-> LS
```

### The request path, end to end

1. `cli.py run --scenario <id>` builds the graph with a `SimulatorSource`, a `SqliteSaver` and a
   `thread_id`, and invokes it with the initial `IncidentState`.
2. `triage` (model) writes `hypotheses`. `router` (a conditional edge, deterministic) scores
   sources against open hypotheses and fans out with one `Send` per source.
3. `logs`, `metrics`, `deploys` call the `EvidenceSource` and append to `evidence` and `actions`
   through `operator.add` reducers, in one super-step. `merge` decrements `investigation_budget`
   and routes to `rca`, back to `router`, or to `escalate`.
4. `rca` (model) writes `root_cause` and `remediation`. The node rejects any citation of an
   evidence id that is not in state and lets `RetryPolicy(max_attempts=3)` retry.
5. `approval` calls `interrupt()` with the remediation, evidence, dry run and rollback. The run
   stops; the checkpoint is the durable boundary. The operator resumes with
   `Command(resume={"decision": ..., "reason": ..., "remediation": ...})`.
6. `execute` runs the executor: registry lookup, parameter schema, preconditions, idempotency key
   `sha256(incident_id + canonical(remediation))`, state and ledger check, dry run to audit log,
   apply, audit log, `execution`. `durability="sync"` around approval and execution.
7. `verify` re-reads the source; symptoms cleared goes to `postmortem` (model), otherwise back to
   `router` or to `escalate`. `recursion_limit=60` is a backstop, never an outcome.

### Boundaries

| Boundary | Direction | Trust |
|---|---|---|
| Anthropic API (`langchain-anthropic`, `anthropic`) | Outbound HTTPS from the four model nodes | Output is validated by Pydantic before entering state |
| LangSmith | Outbound traces when `LANGSMITH_TRACING=true` | Third party; receives prompts and synthetic evidence |
| `EvidenceSource` | Inbound evidence, outbound `apply` | Every payload is untrusted data; scenario 8 is a log injection |
| Scenario JSON files | Read at run time | Authored in-repo; carry ground truth that must never reach the model (`scenario_id` is hidden from it) |
| Runbook YAML | Read and validated at startup | The allowlist; a security boundary |
| SQLite checkpoint file | Local read and write | Holds full run state |
| Audit JSONL | Append-only write | The "who approved what, on what evidence" record |
| API ledger and recordings (`~/.agentops/`) | Local append and write, outside the repository | The ledger is what the cap reads; a recording is replayed in place of a model call, so it is trusted like a model answer and validated the same way |
| Operator (CLI, later console) | Inbound decisions | No authentication in v1 |

## Data inventory

No database tables. No personal, financial, health or special-category data by design.

| Store | Contents | Personal data | Notes |
|---|---|---|---|
| `scenarios/*.json` | Synthetic signals, ground truth, grading key | None | The held-out subset is byte-pinned by `evals/checksums` |
| SQLite checkpoint file | Every `IncidentState` checkpoint per thread | One possible field: `Approval.operator` | If `operator` is an OS username or a real name it is a personal identifier of the operator. Use a role string. |
| `audit/<incident_id>.jsonl` | Proposal, approval, preconditions, dry run, apply, verify | Same `operator` field | `.gitignore` covers `audit/` and `*.db` (confirmed 2026-10-01) |
| LangSmith traces | Prompts, model outputs, evidence | Same `operator` field if traced | Third-party processor; free tier retains base traces 14 days |
| `~/.agentops/replay/`, `~/.agentops/api-ledger.jsonl` | Recorded model answers keyed by a hash of the request; one ledger row per live or replayed call (model, tokens, dollars) | Anything typed at approval reaches the next prompt, and so its recording | Never in the repository; delete the folder to forget every answer |

No storage buckets. No RLS, policies or database functions.
