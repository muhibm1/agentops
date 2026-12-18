# Sealed scoring protocol, AgentOps sealed set 7, 2026-12-18

Written before any incident in this set is run.

- Why a seventh set: sealed set 6 met the 95% bar on every check on frozen commit 0eefac4, but
  missed one incident on each of three checks (root cause 29, outcome 29, judge 29 of 30). Both
  misses have since been fixed: s24 in PR 11 (verify reads back the quiet series a fix can
  break), s15 in commit 7c43d27 (a job that failed behind a dependency that has since recovered
  is named a job failure; decided in code after the model answers, no prompt change). Both fixes
  were tested only on spent set 6. This set scores them on 30 incidents nobody has seen.
- Who wrote it: a separate writer following `BRIEF.md` in this folder: given the scenario
  format, cause labels, runbook, grading convention and the six spent sets (for format and to
  avoid repeating them), told not to read the agent's logic. The person running the score will
  not open any file in `sealed/` or `MANIFEST.md` before scoring; only the file names are listed
  to start the runs.
- Code: muhibm1/agentops at commit 7c43d27 (pushed). No
  source change between this note and the end of scoring.
- Pre-check: all 30 spent set 6 graph runs were replayed on 7c43d27 from their recorded answers
  through the same harness. All finished and scored 30 of 30 on the five code checks; s15 needed
  one new model turn, answered by a fresh answerer, which also confirmed the answerer rig works.
- Data: the 30 files in `sealed/`, checked against `sealed.sha256` just before scoring.
- Systems, model turns, scoring once, checks: exactly as in sets 4 to 6. `graph` (AgentOps) and
  `hitl` (plain LangChain `create_agent` with `HumanInTheLoopMiddleware`, same seven read tools),
  every approval approved, one fresh answerer session per run (Claude Opus) following
  `bench/sealed/answerer_prompt.md`, each scenario run once per system, no rerun, no answer
  edited. A run that cannot finish is scored as it stands. Five deterministic checks for both
  systems, plus the explanation judge on graph runs (one fresh judge session per run).
- Bar: 95% or better (29 of 30) on each check for the graph. The site and README are updated
  only if this set is at least as good as set 6 on every check and better on at least one.
