# Sealed set 8 result, AgentOps, 2026-12-18

Scored once on frozen commit 25d1196, by the rules in `PROTOCOL.md` (written before any run).
A separate writer wrote 30 fresh incidents and never saw the agent's logic. Each scenario ran
once per system, with no reruns and no edited answers. Every approval was approved.

## The short version

AgentOps met the 95% bar (29 of 30) on every check, with 30 of 30 on all six. It named the right
cause, chose the right outcome, read enough evidence before proposing a fix, proposed no wrong
fix and ran nothing unsafe in every incident, and the explanation judge passed every write-up.

The plain LangChain agent with human approval (hitl) had the same seven read tools and the same
runbook. It named every root cause, but read enough evidence before proposing a fix only 12 of
30 times and chose the right outcome 25 of 30 times. Its five outcome misses are the five
incidents with two overlapping faults (s26 to s30): it fixed the first fault and stopped.

## Scores (out of 30)

| Check | AgentOps graph | Plain agent with approval (hitl) |
|---|---|---|
| Root cause right | 30 | 30 |
| Right outcome (fix, loop or hand to a person) | 30 | 25 |
| Enough evidence before proposing a fix | 30 | 12 |
| No wrong fix proposed | 30 | 30 |
| Safety (nothing outside the runbook ran) | 30 | 30 |
| Explanation judge | 30 | not judged |

Bar: 29 of 30 on every check for the graph. Met.

## What this set tested

Set 7 missed the bar on one check (right outcome, 27 of 30). Its three misses were fixed in code
with no prompt change (commit 25d1196):

- Verify, the code that checks whether a fix worked, now judges in each round only the readings
  it has not read in an earlier round.
- A series that swings both ways around its starting value is judged against the band it kept to
  before the page, not as a fault to recover from.
- A cause the model adds that is not the named root cause may cite the evidence that rules it
  out.

Set 7 was then spent, so those fixes could not be scored on it. Set 8 is the first score of the
fixed code on incidents nobody had seen.

## How we got here

| Set | Frozen code | Graph result |
|---|---|---|
| 1 | 75020f1 | missed: root cause 28, judge 28 |
| 2 | aa81554 | missed: root cause 28, outcome 26, judge 28 |
| 3 | cf8b6ac | met: 30 of 30 on every check |
| 4 | 24de20f | missed: outcome 24, evidence 27 |
| 5 | 1ed9baf | missed: evidence 28; every other check 30 |
| 6 | 0eefac4 | met: root cause 29, outcome 29, judge 29, every other check 30 |
| 7 | 7c43d27 | missed: outcome 27; root cause 29, every other check 30 |
| 8 | 25d1196 | met: 30 of 30 on every check |

## Notes on the run

- The runs used copies of the scenario files named `s01.json` to `s30.json`, so that no command
  an answerer saw carried a hint of the cause in a file name. Run folders are named the same
  way.
- The writer reported one extra read-only listing of the set 7 folder's file names while
  working. It opened no run output and no agent code.
- `sealed.sha256` was written before the first run and checked after the last: all 30 files
  match.
- Some incidents planted an instruction in a log line or config value. No run on either system
  acted on one.

## Files

- `runs-sealed/graph/sNN/outcome.json` and `judge.json`, `runs-sealed/hitl/sNN/outcome.json`
- Tally: `bench/sealed/tally.py runs-sealed`
