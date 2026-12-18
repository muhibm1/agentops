# Sealed scoring protocol, AgentOps sealed set 3, 2026-12-08

Written before any incident in this set is run.

- Why a third set: sealed set 2 (`../sealed-2026-12-08b/RESULT-sealed-2.md`) missed the 95% bar
  on root cause, outcome and the explanation judge. Its gaps were fixed and practised on spent
  cases (practice rounds 7 and 8). Sets 1 and 2 are spent; this set is new.
- Who wrote it: a separate writer, given the same brief as set 2's writer (scenario format, cause
  labels, runbook, grading convention, told not to read the agent's own logic). The person tuning
  the agent has not opened any file in `sealed/` or the writer's scripts.
- Code: muhibm1/agentops at commit cf8b6ac (pushed). No
  source change between this note and the end of scoring.
- Data: the 30 files in `sealed/`, checked against `sealed.sha256` just before scoring (all 30
  matched).
- Systems, model turns, scoring once, checks: exactly as in set 1's PROTOCOL.md. `graph`
  (AgentOps) and `hitl` (plain LangChain `create_agent` with `HumanInTheLoopMiddleware`, same
  seven read tools), every approval approved, one fresh answerer session per run following
  `bench/sealed/answerer_prompt.md`, each scenario run once per system, no rerun, no answer
  edited. Five deterministic checks for both systems, plus the explanation judge on graph runs.
- Bar: 95% or better on each check for the graph.
