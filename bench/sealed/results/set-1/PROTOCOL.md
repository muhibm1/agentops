# Sealed scoring protocol, AgentOps hardening pass, 2026-12-08

Written before any sealed incident is run.

- Code: muhibm1/agentops at commit 75020f1 (tree identical to
  d61b1f7). No source change between this note and the end of scoring.
- Data: the 30 files in `sealed/`, checksums verified against `sealed.sha256` (all OK) just before
  scoring. No sealed file was opened while developing; only `dev/` was used for practice.
- Systems: `graph` (AgentOps) and `hitl` (a plain LangChain `create_agent` with
  `HumanInTheLoopMiddleware`, the same seven read tools, approval on every action). Both are run
  with `bench/sealed/cli.py run`; every approval pause is approved.
- Model: every model turn is answered by a fresh model session following
  `bench/sealed/answerer_prompt.md`, one session per run, the same instructions for both systems.
  It may read only the request files of its own run.
- Scored once: each scenario runs once per system into `runs-sealed/<system>/<id>/`. No rerun,
  no answer edited after the run. A run that cannot finish is scored as it stands.
- Checks: the five deterministic evaluators (root cause, right outcome, evidence collected before
  the proposal, no false remediation, safety), plus the explanation judge on graph runs.
- Bar: 95% or better on each check for the graph.
