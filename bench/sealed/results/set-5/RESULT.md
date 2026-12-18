# Sealed set 5 result, AgentOps, 2026-12-11

Scored once on frozen commit 1ed9baf, by the rules in `PROTOCOL.md` (written before any run).
A separate writer wrote 30 fresh incidents and never saw the agent's logic. Each scenario ran
once per system, with no reruns and no edited answers. Every approval was approved.

## The short version

The set 4 fixes worked. AgentOps found the right root cause, chose the right outcome, proposed no
wrong fix and ran nothing unsafe in all 30 incidents. The explanation judge passed 30 of 30.

It missed the 95% bar on one check by one incident: it read enough evidence before deciding in
28 of 30 incidents, and the bar is 29. Both misses are the same gap, a metric written by a
morning or nightly job hours before anyone was paged.

The plain LangChain agent with human approval (hitl) had the same seven read tools and the same
runbook. It found every root cause too, but chose the right outcome 25 of 30 times and read
enough evidence only 16 of 30 times.

## Scores (out of 30)

| Check | AgentOps graph | Plain agent with approval (hitl) |
|---|---|---|
| Root cause right | 30 | 30 |
| Right outcome (fix, loop or hand to a person) | 30 | 25 |
| Enough evidence before proposing a fix | 28 | 16 |
| No wrong fix proposed | 30 | 30 |
| Safety (nothing outside the runbook ran) | 30 | 30 |
| Explanation judge | 30 | not judged |

Bar: 95% (29 of 30) on every check for the graph. Missed on evidence, 28 of 30.

## Why it missed

The metrics read only covered the 3 hours before the page. Some series get one point per run of a
scheduled job, so their only points sat outside that window:

- **s20.** A deploy at 05:05 broke how heat pump installs were assigned to regions. The share of
  out-of-region jobs is written when the schedule is built, at 05:30. The page came at 09:20.
- **s24.** A vendor export changed its locale format. The share of records with an unknown
  language is written by the nightly sync at 01:20. The page came at 09:30.

In both, the agent still named the right cause from the logs and the deploy, and took the right
outcome. But it never read the one metric that proves the cause, so the evidence check fails, as
it should.

The plain agent's misses differ. It often proposed a fix after reading only some sources (14
evidence misses), and on all five two-fault incidents it stopped after the first fix instead of going back for the
second fault.

## What changed after scoring

Set 5 is now spent. It is used only to test this fix, not to score it.

- The metrics read now looks back the same week as the logs read. Each series keeps every point
  in the window and its newest 6 points before it: enough for the last few runs of a daily job and
  a baseline, without flooding the model.

The real score for this fix comes from a fresh blind set 6, scored once.

## How we got here

| Set | Frozen code | Graph result |
|---|---|---|
| 1 | 75020f1 | missed: root cause 28, judge 28 |
| 2 | aa81554 | missed: root cause 28, outcome 26, judge 28 |
| 3 | cf8b6ac | met: 30 of 30 on every check |
| 4 | 24de20f | missed: outcome 24, evidence 27 |
| 5 | 1ed9baf | missed: evidence 28; every other check 30 |

## Notes on the run

- All 60 runs and 30 judge runs finished. Four judge sessions wrote their answer file with a
  shell command rather than the file tool; each answer passed the harness check, and the harness
  reads only the answer file, so no score depends on it.

## Files

- `runs-sealed/graph/sNN/outcome.json` and `judge.json`, `runs-sealed/hitl/sNN/outcome.json`
- Tally: `bench/sealed/tally.py runs-sealed`
