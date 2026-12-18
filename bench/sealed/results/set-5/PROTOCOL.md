# Sealed scoring protocol, AgentOps sealed set 5, 2026-12-11

Written before any incident in this set is run.

- Why a fifth set: sealed set 4 missed the 95% bar on frozen commit 24de20f (outcome 24 of 30,
  evidence 27 of 30), because its time windows assumed an incident is noticed within an hour or
  two of its fault. The fixes (PR 9) were tested only on spent set 4. This set scores them on 30
  incidents nobody has seen.
- Who wrote it: a separate writer given the scenario format, cause labels, runbook, grading
  convention and the four spent sets (for format and to avoid repeating them), told not to read
  the agent's logic. The writer's brief is word for word the set 4 brief with paths updated; it
  was not steered toward or away from slow faults. The person running the score has not opened
  any file in `sealed/` or `MANIFEST.md`; only the file names are listed to start the runs.
- Code: muhibm1/agentops main at commit 1ed9baf (pushed). Since set 4 the only source change is
  PR 9: a week of log history in the logs read (newest 40 lines), a one-day window for
  `target_named_in_logs`, and rollback checks on the targeted deployment. No source change
  between this note and the end of scoring.
- Pre-check: the rig is unchanged since set 4's clean pre-check, and the 12 development reruns on
  spent set 4 on this commit all finished cleanly through the same harness. No further pre-check.
- Data: the 30 files in `sealed/`, checked against `sealed.sha256` just before scoring.
- Systems, model turns, scoring once, checks: exactly as in set 4. `graph` (AgentOps) and `hitl`
  (plain LangChain `create_agent` with `HumanInTheLoopMiddleware`, same seven read tools), every
  approval approved, one fresh answerer session per run (Claude Opus 5.5) following
  `bench/sealed/answerer_prompt.md`, each scenario run once per system, no rerun, no answer
  edited. A run that cannot finish is scored as it stands. Five deterministic checks for both
  systems, plus the explanation judge on graph runs (one fresh judge session per run).
- Bar: 95% or better (29 of 30) on each check for the graph.
