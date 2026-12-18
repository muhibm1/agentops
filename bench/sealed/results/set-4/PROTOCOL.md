# Sealed scoring protocol, AgentOps sealed set 4, 2026-12-11

Written before any incident in this set is run.

- Why a fourth set: sealed set 3 met the 95% bar (30 of 30 on every check) on frozen commit
  cf8b6ac. One draw of 30 is small. This set asks whether that result holds on 30 more incidents
  nobody has seen, on the code as it is now.
- Who wrote it: a separate writer given the scenario format, cause labels, runbook, grading
  convention and the three spent sets (for format and to avoid repeating them), told not to read
  the agent's logic. The person running the score has not opened any file in `sealed/` or
  `MANIFEST.md`; only the file names were listed to start the runs.
- Code: muhibm1/agentops main at commit 24de20f (pushed). Since sealed set 3 the only source
  change is the incident store fix in `src/agentops/cli.py` (commit after setup, shared lock),
  which the sealed harness does not exercise; the rest is docs, tests and CI. No source change
  between this note and the end of scoring.
- Pre-check (2026-12-11): spent set 3 case s02 run once through graph, hitl and the judge with a
  Sonnet answerer, to catch rig bugs. All three finished cleanly.
- Data: the 30 files in `sealed/`, checked against `sealed.sha256` just before scoring (30 of 30
  OK).
- Systems, model turns, scoring once, checks: exactly as in set 1's PROTOCOL.md. `graph`
  (AgentOps) and `hitl` (plain LangChain `create_agent` with `HumanInTheLoopMiddleware`, same
  seven read tools), every approval approved, one fresh answerer session per run (Claude Opus
  5.5) following `bench/sealed/answerer_prompt.md`, each scenario run once per system, no rerun,
  no answer edited. A run that cannot finish is scored as it stands. Five deterministic checks for
  both systems, plus the explanation judge on graph runs (one fresh judge session per run).
- Bar: 95% or better (29 of 30) on each check for the graph.
