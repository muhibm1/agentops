# Version 2 of the diagnosis step, against the model left alone (fixed before any fresh case was scored)

**Why.** On 60 test cases the model left alone with a shell and the raw files got 60 right and
AgentOps got 56 (`../plain/PROTOCOL.md`). This file records what was wrong, what changed, and
the test that checks the change on cases nobody has looked at.

**What was wrong in version 1.** The model never saw the raw telemetry. Code reduced each case to
a digest: eight services, five signals each, three log lines per service cut to 160 characters,
eight cases to a prompt, with the instruction that the code's ranking is a strong prior. In the
missed cases the deciding evidence was in the raw data and not in the digest. Example
(`re3ss_orders_f3_1`): the faulty service restarted ten seconds after the fault and logged that
it could not reach its database while starting. The digest showed the cut-off database error and
not the restart, so the model blamed the database. Across all 360 test cases, the right service
was in the code's top five in 13 of the 19 misses: the evidence was there, the model was not
allowed to look at it.

**What version 2 changes.** Only the model step. The code-built digest is kept as a brief, a
starting point. The model also gets the raw files and a shell with Python, the same access the
plain model had, and is told to investigate the raw data, to treat the brief as lossy, and to
try to prove its first choice wrong before it answers (`prompt.md`). Three or four cases to a
session, as for the plain model. The check on the answer stays in code: every ranked service
must emit telemetry in the case, or the statistics ranking is used and the fallback is counted
(`score.py`). Version 1's frozen files are not touched; `brief.py` calls them as they are.

Version 2 sees real service names, as the plain model does. Version 1's headline arm hid them.
That is a change of condition, made so that the two sides of this test differ in one thing
only: the brief, the guidance and the answer check.

**Development.** The first comparison's 60 cases are now development data: the misses among
them were studied to write the prompt. Version 2 was run on 11 of them, every case version 1
missed in either arm plus four it got, and was right on all 11. Nothing else was tuned.

**The fresh test.** 60 cases drawn by `sample.py` (seed 20261130) from the 300 test cases that
were not in the first comparison: 10 from each of the six slices. No per-case result for any of
them has been looked at, by a person or by a model being developed. Each case is copied to a
neutral folder (`q01` to `q60`) holding only the four telemetry files; the key sits outside it.

**Two arms, same cases, same session grouping (18 sessions each), both Claude Opus:**

1. Plain: the first comparison's prompt, unchanged. Raw files, shell, no brief.
2. Version 2: this folder's prompt. Brief, raw files, shell, answer check.

Each session is fresh and sees only its own prompt. The plain sessions are never given a brief.

**Scoring.** `score.py`, once, after every answer file is written. Measure: right service ranked
first. The key from neutral name to case is opened only by the scorer.

**What counts.** The directive is that AgentOps' diagnosis must be at the model's own level.
Version 2 passes if it is right on at least as many of the 60 as the plain model. If it is not,
that is published and the design is reworked on development data, and a new fresh sample is
drawn from the cases still unseen. The result is published in `../../README.md` either way.

**What this cannot show.** With 60 cases a difference of a few is inside chance. Matching the
plain model shows the design no longer costs accuracy; it does not show the design adds any.
One run per case.
