# Sealed scoring protocol, AgentOps sealed set 6, 2026-12-11

Written before any incident in this set is run.

- Why a sixth set: sealed set 5 met the bar on every check but one on frozen commit 1ed9baf
  (evidence 28 of 30, bar 29). Both misses were metrics written once per run of a scheduled job,
  hours before the page, outside the three-hour metrics window. The fix (PR 10) was tested only on
  spent set 5. This set scores it on 30 incidents nobody has seen.
- Who wrote it: a separate writer given the scenario format, cause labels, runbook, grading
  convention and the five spent sets (for format and to avoid repeating them), told not to read
  the agent's logic. The writer's brief is word for word the set 4 and set 5 brief with paths
  updated. The person running the score will not open any file in `sealed/` or `MANIFEST.md`
  before scoring; only the file names are listed to start the runs.
- Code: muhibm1/agentops main at commit 0eefac4 (pushed). Since set 5 the only source change is
  PR 10: the metrics read reaches back a week, keeping every point in the window and the newest 6
  points before it per series. No source change between this note and the end of scoring.
- Pre-check: the rig is unchanged since set 4's clean pre-check; set 5's 90 runs and the 6
  development reruns on spent set 5 on this code all finished cleanly through the same harness.
  No further pre-check.
- Data: the 30 files in `sealed/`, checked against `sealed.sha256` just before scoring.
- Systems, model turns, scoring once, checks: exactly as in sets 4 and 5. `graph` (AgentOps) and
  `hitl` (plain LangChain `create_agent` with `HumanInTheLoopMiddleware`, same seven read tools),
  every approval approved, one fresh answerer session per run (Claude Opus 5.5) following
  `bench/sealed/answerer_prompt.md`, each scenario run once per system, no rerun, no answer
  edited. A run that cannot finish is scored as it stands. Five deterministic checks for both
  systems, plus the explanation judge on graph runs (one fresh judge session per run).
- Bar: 95% or better (29 of 30) on each check for the graph.
