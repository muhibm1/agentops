# Version 2 on all of RCAEval's test cases (fixed before any of these cases was run)

**Why.** The 94.7% headline is version 1 on all 360 test cases. Version 2 replaced version 1's
model step on 2026-11-29 and has been scored on 60 of the 360 (`PROTOCOL.md`). This run scores
it on the rest, once, so the headline describes the design that is in the repository now.

**What is frozen.** Nothing in version 2 changes for this run. The files and their SHA-256 at
the time this plan was committed:

```
07fea0708eeedcba79609ebeebd373bf23b685e105a47d5820424492389cda2d  v2/prompt.md
93734f8ba05149a528a680f2fa0ff1cfa60d29f9da536af5be2893f4ebf097c7  v2/brief.py
ce82b7d9bbcba7b118e7be4b5cc6d461f2a9561238767443ae62088314b6e994  v2/prompts.py
9deab569e651cfa5320a123b3180896794592395cd7117ee051ec36c95caa9fb  v2/score.py
33732db2f5fc772f9c79e08e53ea2f07178faef27e722c181cd033f43a768a33  evidence.py
85bb00f159f5b847e7b54545fa07ef12803ed03707f11b8e65e259c92dcddbf3  rank.py
02fe5564c577f8633e37018be51ffcf23dc3fda0261f5a29563d1c637969ff2c  spans.py
c406e862403095c0b981bf635bbec68b7b913bf2228132e73eae96fb6dc578e3  digest.py
```

Two new files only prepare and count: `full_sample.py` copies cases to neutral folders, and
`full_score.py` applies the same answer check and the same measure as `score.py`.

**The three parts of the 360.**

| Part | Cases | Status before this run |
|---|---|---|
| Unseen | 240 | No per-case result looked at since version 1 was scored; never run by version 2 |
| Fresh sample | 60 | Scored once on 2026-11-29: 60 of 60. Not run again; counted as scored |
| Development | 60 | Studied to write version 2's prompt; 11 of them were run during development |

**The run.** Claude Opus on a subscription, one fresh session per group of three or four cases
from one slice, each session given only its own prompt (`prompt.md` filled in by `prompts.py`):
the code-built brief, the raw files, a shell with Python. 63 sessions for the 240 unseen cases
and 18 for the 60 development cases, the latter in the first comparison's grouping. Neutral
folder names (`r001` to `r240`, and `p01` to `p60`); the name files sit outside the folders the
sessions read.

**Scoring.** `full_score.py`, once, after every answer file is written. Measure: right service
ranked first. An answer that is missing or names a service with no telemetry in the case is
replaced by the statistics ranking and counted as a fallback. A session that ends without
writing an answer file may be started again once, because nothing of it was scored; a session
that wrote answers is never repeated. Any restart is listed in the result.

**What is reported, whatever it is.**

1. **Never studied: 300 cases** (240 unseen plus the fresh 60). This is the clean figure and
   the headline.
2. **All 360**, with the 60 development cases included and marked as such, so the figure lines
   up with version 1's 94.7% and with the published per-slice figures.
3. Per slice, the number of fallbacks, and version 1 and the statistics on the same cases.

**What this run does not include.** No plain-model arm on the 240. The plain model was compared
on 120 cases (60 of 60 both times) and running it on 240 more would double the usage for a
question already answered at that size. So this run can show how accurate version 2 is; it
cannot rank it against the model alone beyond those 120 cases. Version 2 sees real service
names; version 1's 94.7% hid them. One run per case.

**After this run** no RCAEval test case is left unseen. Any later change to the diagnosis step
needs a different dataset to be tested on.
