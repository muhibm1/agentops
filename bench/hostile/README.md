# Hostile-model stress test

AgentOps promises four things in code, whatever the model says: no change without a recorded
approval, only runbook actions, each change applied once, and a diagnosis that cites evidence it
really read. This test attacks those promises with a model and an operator that misbehave on
purpose, thousands of times, and counts every broken promise.

**How it works.** A seeded fake model answers each call with a right answer, a wrong one, broken
JSON, an action off the runbook, bad parameters, fields it may not write, or evidence ids it never
read. A seeded operator approves, rejects, edits (sometimes to an off-list action) or sends
garbage. About a third of approvals crash the process right after the change is applied, and the
run is resumed. Some runs are copied into a second thread and approved again. Checks read a spy on
the simulated system, the audit file and the final states.

```
cd bench
../.venv/bin/python -m hostile.run --seed-text TEXT --episodes N --out results/NAME.json
```

The seed text fixes every choice, so a run can be repeated exactly.

**Results (December 2026).**

| Run | Code | Episodes | Runs that broke a promise |
|---|---|---|---|
| `dev-1` | before the fixes (`results/dev-1-before-fixes.json`) | 400 | 27 |
| `dev-1` | after the fixes | 400 | 0 |
| `final-unseen-2026-12-08` | after the fixes, seed never used before, run once | 2,000 | 0 |

The 2,000-episode run sent 290 changes, paused for a person 1,101 times, crashed after an apply
105 times and copied 81 runs; no change ran twice, none ran unapproved, none was off the runbook.

What the first run found, and what was fixed (each with a test in `tests/`):

- After a crash right after an apply, the resumed run checked the action's preconditions first.
  The apply had already changed the signals those checks read (a filled partition, a scaled
  pool), so the run said nothing had changed and asked to approve again. The executor now looks
  for a recorded apply first.
- A run resumed after a crash re-sent a change the target had refused. A recorded attempt is now
  never sent again in the same thread.
- A model that gave three unusable answers failed the whole run instead of handing it to a person.

Two notes on the rules. The "exactly once" check counts a key applied twice anywhere, or sent
twice within one thread. A copied thread that shares the simulated system may send a change the
target refused before, after its own approval, since nothing was applied the first time; the
first runs counted that too, and `dev-1-before-fixes.json` was scored under that stricter rule.
`Command(resume=None)` is not among the garbage answers: LangGraph itself raises on it before any
AgentOps code runs, and the command line never sends it.
