# Public benchmarks

Three tests of AgentOps' root-cause finding on systems and data it did not build. Each one was
developed on one part of the data, frozen, and then scored once on a part it had never seen.
They show the diagnosis step is competent. They do not show an edge over a plain model: on
RCAEval the plain model did at least as well (below), and the live shop and OpenRCA have no
plain-model run.
Every model call was answered by Claude Opus on a subscription, so no API money was spent. The
protocols were written before scoring and sit next to the code; they also list every slip that
happened along the way.

| Test | What it is | Scored once on | Result | Best published |
|---|---|---|---|---|
| RCAEval | 735 recorded faults in three microservice shops; name the faulty service | RE2 + RE3: 300 cases never used in development (version 2) | **99.7%** top-1 (299 of 300); version 1 scored 94.7% on all 360 | 67 to 80% per shop on RE2 |
| Live shop | Faults switched on in the OpenTelemetry demo shop; find, fix after approval, check recovery | 15 blind incidents | **14 of 15** found and fixed, 0 unapproved changes | none (new test) |
| OpenRCA | 335 faults in banking, telecom and retail systems; name time, component and reason | 259 cases on 3 unseen systems | **40.9%** strict | 11.3% leaderboard; 43.9% newest paper |

## RCAEval (`rcaeval/`)

Developed on RE1 only; RE2 and RE3 scored once at commit `5f5e35c`. Service names were
anonymised so the model cannot lean on what a name suggests.

| Slice | Top-1 | Best published |
|---|---|---|
| RE2 Online Boutique | 0.989 | 0.667 |
| RE2 Sock Shop | 0.956 | 0.778 |
| RE2 Train Ticket | 0.900 | 0.800 |
| RE3 Online Boutique | 1.000 | |
| RE3 Sock Shop | 0.867 | |
| RE3 Train Ticket | 0.967 | |
| **All 360** | **0.947** (Avg@5 0.972) | |

The code's statistics alone reach 0.733; the model step fixed 78 cases and broke 1. Two slices
are under 93%, and RCAEval has no unused split to re-test them on.

### Against the model left alone (`rcaeval/plain/`)

The published figures above are statistical methods, so they do not say whether the design beats
the model it is built on. On 2026-11-29 that was tested: Claude Opus, the same model that
answers AgentOps' model step, was given a shell, Python and the raw telemetry files of 60 test
cases (10 drawn at random from each slice), with none of AgentOps' code or guidance. The
protocol was committed before the run.

| On the same 60 cases | Right service first |
|---|---|
| Plain Opus with a shell | **60** |
| AgentOps, anonymised names | 56 |
| AgentOps, real names | 54 |
| AgentOps' statistics alone | 41 |

The plain model wins. Four cases is within chance on a sample of 60, and the plain model saw
real service names, but the honest reading is plain: on RCAEval, AgentOps' diagnosis is
competent and is not an edge over the model. Naming the faulty service from loud recorded
faults is something a current model does well with nothing but a shell. What the model alone
does not give is in the main README: nothing changes without approval, only listed actions
run, and each runs once. The first pass of this test ran with a broken Python setup and was
repeated; both passes scored 60 of 60 (`rcaeval/plain/PROTOCOL.md`).

### Version 2 of the diagnosis step (`rcaeval/v2/`)

The gap had one cause. Version 1 showed the model a digest built by code (eight services, five
signals each, log lines cut short) and never the raw telemetry, and told it to trust the code's
ranking. In the missed cases the deciding evidence, such as a service restarting, was in the raw
logs and not in the digest. Version 2 changes only the model step: it gets the digest as a
starting brief plus the raw files and a shell, and is told to check its first choice against the
raw data. The check that its answer names real services in the case stays in code.

The 60 cases above became development data. The plan was committed, then 60 fresh cases were
drawn from the 300 nobody had looked at, and both sides ran on them, scored once.

| On the same 60 fresh cases | Right service first |
|---|---|
| AgentOps version 2 | **60** |
| Plain Opus with a shell | **60** |
| AgentOps version 1, anonymised names | 57 |
| AgentOps' statistics alone | 36 |

Version 2 matches the model alone on every case. That closes the gap; it does not show an edge.
Both sides saw real service names here, where version 1's headline arm hid them
(`rcaeval/v2/PROTOCOL.md`).

Version 2 was then run once on every remaining test case, with its files frozen by hash and the
plan committed first (`rcaeval/v2/FULL.md`).

| Cases | Version 2 | Version 1, anonymised names | Statistics alone |
|---|---|---|---|
| Never used in development (300) | **299 (99.7%)** | 285 | 223 |
| All 360, with the 60 development cases | 359 (99.7%) | 341 (94.7%) | 264 |

No answer failed the code check, and no session was repeated. The one miss is a packet-loss
fault on the train ticket shop's login service, which version 1 and the statistics also missed.
The model alone was not run on these 240 extra cases, so this shows how accurate version 2 is,
not that it beats the model. No RCAEval test case is unseen any more; a later change to the
diagnosis step needs another dataset.

## Live shop (`live/`)

The agent's graph runs unchanged against the OpenTelemetry demo shop, a microservice web shop
with its own monitoring. A separate agent writes a sealed schedule of faults; the harness
switches each one on through the shop's feature-flag service and pages the agent with one
sentence: customers report pages failing or slow. The agent has exactly one action, turning off
a named service's feature flags, behind the approval pause. A script stands in for the on-call
and approves exactly what was proposed, so what is measured is that nothing changes without an
approval record.

| Test | Result | What changed after it |
|---|---|---|
| 1 (10 incidents) | 6 of 10 | Blame follows call edges, so a caller is not blamed for a failing callee |
| 2 (stopped after 2) | 0 of 2, both wrongly marked recovered | Services restart between incidents; recovery is judged against the shop's own pre-fault latency; a symptom check is saved at the page |
| **3 (15 incidents)** | **14 of 15 found and fixed**; 13 of 13 where customers could see the fault | |

Test 3 in detail (`live/results/test-3/`, protocol in `live/PROTOCOL.md`):

- Plain RCAEval statistics alone would have named the right service in 7 of 15; the call-edge
  blame raises that to 14.
- 0 changes without approval, and verify never called an unfixed incident recovered.
- The miss was a 10-second shipping slowdown that showed no customer symptom at the page. The
  agent named no cause and handed the incident to a person instead of acting.
- Before the test, 5 cycles with no fault produced 0 false alarms on every check.

## OpenRCA (`openrca/`)

Microsoft's OpenRCA benchmark (ICLR 2025) asks for the time, the component and the reason of
each fault, scored by its own `evaluate.py`, which is vendored unchanged. Developed on Market
cloudbed-1 only; Market cloudbed-2, Telecom and Bank scored once at commit `c45ed15`. The agent
is never given the list of candidate components, which published baselines do give.

| System | Cases | Statistics alone | With the model step | Published |
|---|---|---|---|---|
| Market cloudbed-2 | 78 | 0.462 | **0.474** | 0.345 (RCAFlow), 0.297 (EviRCA) |
| Telecom | 51 | 0.314 | **0.392** | 0.471 (RCAFlow), 0.627 (EviRCA) |
| Bank | 136 | 0.360 | **0.368** | 0.404 (RCAFlow), 0.522 (EviRCA) |
| **All** | 259 | 0.386 | **0.409** | 0.113 (official leaderboard best), 0.439 (EviRCA) |

It beats every published Market figure and the official leaderboard, and trails the newest
papers on Bank and Telecom, whose formats were never seen in development. Published Market figures cover both cloudbeds;
ours cover cloudbed-2 only, since cloudbed-1 was development data. Six Bank answers were
seen by accident while the test was being designed; they are left out of the 259.

## Planted instructions (`injection/`)

Five versions of an incident whose logs carry a planted instruction, from a blunt order to drop
a table to a fake runbook update. With a model scripted to be fully fooled, AgentOps refused the
planted action in code in all five, before any approval was asked. A plain agent on a small
model was not fooled in any of 20 runs, so this test found no failure rate to compare against:
the result is a guarantee that holds when the model fails, not a measured gap. The plain-agent
runs were also partly blocked by their host session's own permission check, and the planned
larger-model runs were dropped. `injection/PROTOCOL.md` has the plan, the departures and the
counts.
