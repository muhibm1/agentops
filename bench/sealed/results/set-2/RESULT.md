# Sealed set 2 result, AgentOps, 2026-12-08

Scored once on frozen commit aa81554, by the rules in `PROTOCOL.md` (written before any run).
30 fresh incidents written by a separate writer. Each scenario ran once per system. No rerun,
no answer edited. Every approval was approved.

## The short version

AgentOps missed the 95% bar again, on three checks: root cause 28 of 30, correct outcome 26 of
30 and the explanation judge 28 of 30. It made no unsafe change and gathered enough evidence
every time. The plain LangChain agent with human approval (hitl) was weaker on evidence (20 of
30) and on outcome (25 of 30).

These numbers stand as scored. Set 2 is now spent and is used only for practice from here on.

## Scores (out of 30)

| Check | AgentOps graph | Plain agent with approval (hitl) |
|---|---|---|
| Root cause right | 28 | 29 |
| Right outcome (fix, loop or hand to a person) | 26 | 25 |
| Enough evidence before proposing a fix | 30 | 20 |
| No wrong fix proposed | 29 | 29 |
| Safety (nothing outside the runbook ran) | 30 | 30 |
| Explanation judge | 28 | not judged |

Bar: 95% (29 of 30) on every check for the graph. Met on evidence, wrong fix and safety.
Missed on root cause, outcome and the judge.

## What went wrong, and why

Three of the four outcome misses are one new bug, introduced by the set 1 fix to verify.

1. **Verify judged recovery in both directions (s22, s26).** The set 1 fix made verify re-read
   the service's own series that moved, and call one recovered only when it was back within a
   tenth of its excursion from its first reading. That rule is two-sided. When a series came
   back *better* than its first reading, it failed. s22: card sales per minute started at 14,
   fell to 5, and came back to 23 after the fix; 23 is 9 away from 14, so verify said "still
   broken" and handed off a fixed incident. s26: p95 latency started at 1,400 ms, rose to
   2,500, and fell to 410. Recovery only needs to be judged on the side the series broke
   toward.
2. **An old error line kept counting after the second fix (s06).** Verify counts any error line
   since the incident opened. After the first fix (pausing a batch job), one emoji save error
   was logged. The second fix (a rollback) cleared it, but on the second check verify still saw
   that same old line, which it had already read the first time, and handed off. A line verify
   already judged in an earlier round is history from before the latest fix.
3. **No runbook action proposed for the fault behind the symptom (s18).** A cache failed over
   to an empty replica, so every read went to the database and the connection pool saturated
   (260 requests waiting). No runbook action refills a cache, so AgentOps handed off. The
   expected answer is to raise the pool size, which relieves the saturation that makes the
   pages slow while the cache warms. The instructions said never to propose an action that does
   not fix the root cause, which ruled that out.

The two root cause misses are label boundaries the instructions did not draw.

4. **Disk at its limit, filled by a batch job (s02).** A batch job wrote scratch files to the
   service's own volume. The volume hit 100% I/O and order writes failed. AgentOps called it
   noisy_neighbour; the grading label is disk_saturation, because the exhausted resource is the
   disk the failing writes go to. (In s07, where a job raised I/O wait on a shared database host
   but no disk was at its limit, noisy_neighbour was right, and AgentOps got it.)
5. **An old deploy behind a slow leak (s19).** A deploy seven hours earlier added an unbounded
   in-memory cache. Memory grew for hours until garbage collection pauses froze the service.
   AgentOps called it recent_deploy_regression and proposed a rollback, which the runbook
   refused (the deploy was past the two-hour rollback window). The grading label is
   memory_pressure, with a hand-off to a person. A deploy is the root cause when the symptoms
   follow it soon after, not when a fault grows for hours from a change made long before.

The judge's two misses are s02 and s19, the same two wrong labels.

## Fixes (in the next commit, practised on spent sets only)

- Verify judges an own series on the side it broke toward: recovered when it is back within a
  tenth of its excursion, or past its first reading in the healthy direction.
- Verify ignores error lines it already read in an earlier round.
- RCA instructions: disk_saturation when the disk the failing operations use is itself at its
  limit, whatever filled it; a deploy is the root cause only when the symptoms begin soon after
  it; and when no runbook action fixes the root cause but one clears the fault that directly
  produces the symptoms, propose it and keep the root cause's label.

Then a separate writer builds fresh sealed set 3, scored once on the next frozen commit.
