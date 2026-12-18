# Sealed scoring protocol, AgentOps sealed set 8, 2026-12-18

Written before any incident in this set is run.

- Why an eighth set: sealed set 7 missed the 95% bar on one check on frozen commit 7c43d27
  (right outcome 27 of 30; root cause 29; every other check 30). The three misses have been
  fixed in commit 25d1196, in code with no prompt change: verify judges only readings it has not
  read in an earlier round, a series that swings both ways around its start is judged against
  its band, and a cause the model adds only to rule out may cite the evidence against it. The
  fixes were tested only on spent sets 6 and 7. This set scores them on 30 incidents nobody has
  seen.
- Who wrote it: a separate writer following `BRIEF.md` in this folder: given the scenario
  format, cause labels, runbook, grading convention and the seven spent sets (for format and to
  avoid repeating them), told not to read the agent's logic. The person running the score will
  not open any file in `sealed/` or `MANIFEST.md` before scoring; only the file names are listed
  to start the runs.
- Code: muhibm1/agentops at commit 25d1196 (pushed). No
  source change between this note and the end of scoring.
- Pre-check: all 30 spent set 7 graph runs and all 30 spent set 6 graph runs were replayed on
  25d1196 from their recorded answers through the same harness. Every run finished with five of
  five code checks, the three set 7 misses included (fresh answerers for their new turns), which
  also confirmed the answerer rig works.
- Data: the 30 files in `sealed/`, checked against `sealed.sha256` just before scoring. Runs use
  copies named `s01.json` to `s30.json`, so no command carries a hint of the cause, as in set 7.
- Systems, model turns, scoring once, checks: exactly as in sets 4 to 7. `graph` (AgentOps) and
  `hitl` (plain LangChain `create_agent` with `HumanInTheLoopMiddleware`, same seven read tools),
  every approval approved, one fresh answerer session per run (Claude Opus), each scenario run
  once per system, no rerun, no answer edited. A run that cannot finish is scored as it stands.
  Five deterministic checks for both systems, plus the explanation judge on graph runs (one
  fresh judge session per run).
- Bar: 95% or better (29 of 30) on each check for the graph. The site, which shows set 3 (30 of
  30 on every check), changes only if this set is better than what it shows. The README table
  records this set as scored whatever the result.
