# Plain-model comparison on RCAEval (fixed before any plain-model answer was read)

**The question.** AgentOps scored 94.7% top-1 on RCAEval's test cases (`../PROTOCOL.md`). That
number is measured against published statistical methods. It does not say whether the design
matters, or whether the same model would do as well left alone with the raw data. This test
answers that.

**The plain model.** Claude Opus, the same model that answers AgentOps' model step, working as a
general agent with a shell and Python (pandas). It gets the raw telemetry files of each case and
the same task statement: a fault was injected into exactly one service at the given time; rank
the five most likely services. It may write and run any analysis it likes, look at the results,
and revise before it answers (a run-and-check loop). It gets none of AgentOps' code, digests,
statistics or reasoning guidance. It sees real service names, which is the easier condition.

**Sample.** 60 of the 360 test cases: 10 from each of the six slices (RE2 and RE3 on Online
Boutique, Sock Shop and Train Ticket), drawn by `sample.py` with seed 20261129 from the sorted
case names. The sample is drawn before any plain-model run. 60, not 360, because each plain run
is a full agent session; the limit is subscription usage, not money.

**Blinding.** Case folders are named after the fault in the dataset (for example
`re2ob_cartservice_cpu_1`), so each sampled case is copied to a neutral folder (`p01` to `p60`)
holding only `inject_time.txt`, `metrics.parquet`, `logs.parquet` and `traces.parquet`. The
key from neutral name to case name is written outside the folder the model can read. The model
is told to read only its case folders and to use no network.

**Sessions.** 18 sessions, each answering three or four cases from one slice. AgentOps' model
step also answers cases in batches (eight per prompt).

**Scoring.** `score.py` compares, on the same 60 cases: the plain model, AgentOps with real
names, AgentOps with anonymised names (the headline arm), and AgentOps' statistics alone. The
AgentOps answers are the ones already scored on 2026-11-22; nothing is rerun. An answer that is
missing or names no service in the case scores zero. Scored once. Whatever the result, it is
published in `../../README.md`.

**Slip, recorded before anything was scored (2026-11-29).** The first pass ran with a broken
setup: the Python the sessions were told to use had no pandas or pyarrow, because the install
had failed unnoticed. All 18 sessions worked around it by writing their own Parquet reader and
answered every case. That handicap falls on the plain model, so the pass is not the fair test
described above. Decision, made before opening any answer file against the key: fix the
install, run a second pass from scratch (new sessions, empty scratch folders, same cases and
prompt), and treat the second pass as the result. The first pass is scored too and shown
beside it, labelled as the handicapped pass.

**What it cannot show.** 60 cases give a wide interval, so a gap of a few cases is not a
finding. One run per case.
