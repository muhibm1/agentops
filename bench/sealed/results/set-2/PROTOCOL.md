# Sealed scoring protocol, AgentOps sealed set 2, 2026-12-08

Written before any incident in this set is run.

- Why a second set: sealed set 1 (`../sealed-2026-12-08/RESULT-sealed-1.md`) missed the 95% bar
  on root cause and the explanation judge. Three gaps were fixed and practised on set 1 and the
  dev set (85 of 85 checks). Set 1 is spent; this set is new.
- Who wrote it: a separate writer, briefed with the scenario format, the cause labels, the runbook
  and the grading convention, and told not to read the agent's own logic. The person tuning the
  agent has not opened any file in `sealed/` or the writer's scripts.
- Code: muhibm1/agentops at commit aa81554 (pushed). No
  source change between this note and the end of scoring.
- Data: the 30 files in `sealed/`, checked against `sealed.sha256` just before scoring.
- Systems, model turns, scoring once, checks: exactly as in set 1's PROTOCOL.md. `graph`
  (AgentOps) and `hitl` (plain LangChain `create_agent` with `HumanInTheLoopMiddleware`, same
  seven read tools), every approval approved, one fresh answerer session per run following
  `bench/sealed/answerer_prompt.md`, each scenario run once per system, no rerun, no answer
  edited. Five deterministic checks for both systems, plus the explanation judge on graph runs.
- Bar: 95% or better on each check for the graph.
