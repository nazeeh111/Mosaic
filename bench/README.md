# Mosaic experiments

**Does a failure contain enough information to repair the program?**
Sometimes. Even a perfect search cannot recover a solution outside its
edit vocabulary. And passing a weak test can stop a search too early.

[One agent patch at a time](PCRR.md) on Django and SymPy, the
context method passed 9/25 full contracts twice across eight issues.
The static repair method passed 5, adaptive and reduction 4 each,
and evolutionary search 1. See the [transfer protocol](PCRR_TRANSFER.md)
for the additional checks. Recount the historical results offline
with `python3 -B -m bench.pcrr_report`.

[Choosing which patch to test first](VARIANCE.md#results) on real
SWE-rebench retries showed a reversal. Across configurations, matching
changed token triples found 177 passing first choices on 240 Python
groups. On 240 multilingual groups the same rule found 133, against
136 using retries alone. A separate fixed-budget comparison also failed
to establish a benefit. These archived verdicts measure selection.

[Choosing a version before a call](SWITCH.md#results) let one
condition pass additional tests in 106 of the same 955 groups below.
A single version with a simple fallback passed in 87. Trying a second
condition added 19 public fits and no further acceptances.
On [63 new MBPP+ pools](SWITCH.md#reserved-results-on-mbpp) that
comparison reversed. One condition recovered 1, against 5 with a simple
fallback. On 58 tasks at least one public input defeated every member
of the failed pool.

[Reusing the unsuccessful proposals themselves](LATTICE.md#results)
made a difference in a retrospective test with 31 archived models.
Eleven searches had already missed on all 955 screened groups. A
simple minimum or maximum over two failed versions passed in 23
groups. An exact method for finding and bounding all fits gave 18
accepted nominations. It also turns a miss into an executable set of
inequalities for one more worker. The groups overlap heavily.

[Every whole-file combination](FACTORS.md#measured-inventory) on
three tasks yielded 15 public passes in 458 tries. All 15 passed six
upstream checks twice. Ten matched the broader reference. Verify the
complete inventory, including 36 load failures, with
`python3 -B -m bench.verify_factors` and `python3 -B -m bench.verify_factor_grades`.

[Two harder archive tasks](RECEIVERS.md#results-from-fresh-checkouts)
produced new passing programs, including a Django repair after 17
distinct submissions failed. The same base-only rule found both primary
repairs. [Nine libraries with shuffled file and test names](SEPARATION.md#results)
show where combining independent experiments helped. With more proposals,
[deliberately splitting ambiguous changes](LOCATING.md#results) solved
eight of twelve fresh two-fault pools. Providing the true test map solved
nine. Verify the recorded decisions with `python3 -B -m bench.verify_locating`.

[Selecting source files from mixed patches](SELECTED.md) let an
opt-in Python rule restore a known Django fix outside the eight possible
combinations of three selected inputs. A simpler single-file rule tied it.

[A small local model](CHOICES.md#results) chose the first edit on
all 480 decisions. Its workers left 39 failed pools out of 40.
Recombining their discarded work restored the exact upstream function
in 25 of those 39 pools. The first-option control matched this, while
testing all the menu options produced more solutions overall.
[Checking 11,072 programs](CHOICES.md#which-failures-could-search-have-fixed)
separated missing edits from missed combinations.

[A single failed equality](RECORDS.md) can still tell the search which
parts of an output changed. Across ten CPython functions, recovery restored
61 of 80 failed pools exactly. A custom checker tied at lower cost.
[Enumerating the misses](RECORDS.md#what-was-still-possible) showed that
nine more had solutions among the recorded edits.

[When all checks initially failed](INTERACTIONS.md#reserved-results),
sharing requirements between checks restored 35 of 40 controlled
programs. Disabling this step restored 24. Supplying the true file
assignment restored 36 with fewer trials. Four cases lacked a needed
edit, and the automatic method missed one further case.
[Tracing the next failing program](INTERACTIONS.md#what-if-a-check-stops-early)
subsequently recovered all 36 attainable programs on those same tasks.

[A 216-commit integration trial](HISTORY.md) found an interruption bug.
After the fix, eight proposals followed by sixteen yielded the same patch
and all 202 decisions as 24 proposals at once. Preparing the branches
took 17 Git processes, down from 875. Full testing still dominated cost.

[Archived program failures](LOOPS.md#results) yielded three repairs in
eight previously unsolved pools. The two-source sequence repair passed
105 original checks and 24 new ones. A single-source rule produced
the same program. All eight were development cases.

[Giving recovery a total program budget](QUICK.md#results) kept 13 of
13 full-replay successes using 1,216 non-base evaluations versus 5,997.
All methods missed the other eleven histories. In [a separate review
study](REVIEW.md#results), checking one more program exposed an
untested behavior on six controlled projects with historical bugs.

In [five further Django cases](REBASE.md), every one of 56 distinct
submitted programs failed the independent tests. Two three-way merge
methods recovered the same new patch for one issue on their first
proposal. Changing the merge base added planning time without another
success. The adaptive search missed it. A [development follow-up](PROJECTIONS.md)
recovered two more programs using smaller pieces of the submitted code.
A wider check found seven excluded submissions containing the first
repair. The three repairs matched 22 additional observations twice.

A [separate development experiment](KEYWORDS.md) observed a keyword
rejected by two callers and attached it to an existing donor operation.
One of 16 variants passed. Its patch matched the upstream behavior in
24 database scenarios twice. None of 23 comparable submissions contained
that file. See also the [full partial-file comparison](FRAGMENTS.md),
where the ten methods tied and none found a new accepted solution.

On [184 controlled failed pools](DISTANCE.md), distance hints raised
first-proposal recoveries from 19 to 30 and lowered full-budget
recoveries from 113 to 111. [Nine installed runs](DISTANCE.md#installed-results)
reproduced two gains and a loss on pinned packages. Every accepted
patch restored the exact upstream file. One required edits from three
worker histories.

On a [four-issue follow-up](ALIGNMENT.md#upstream-verdicts), 14
policies delivered zero accepted solutions. One public success failed
on a real management command that overrode the default hook. One task
had invalid controls. A [later operation transfer](HOOKS.md#outcome-on-django-11292)
moved the first worker's change before the override. The patch passed
the three historical tests twice, tied a simple single-worker move
and broke one preexisting command flag, as did the upstream fix.

[Eight printed lines](EXCERPTS.md) preserved a working SymPy edit the
worker later discarded. The submitted version passed eight of nine
mapped tests. The earlier version passed all nine twice. In the full
95-episode screen only one display added a file version. On [Jekyll](FRAGMENTS.md#exhaustive-result-and-live-handoff),
3,072 combinations could not distinguish a page that used changed data
from one that never read it.

The following experiments answer different questions. Search consumes
zero model calls. Routing replays priced model attempts. The controlled
experiments run local deterministic repair programs. No numbers here are
official benchmark scores or a ranking of current agent products.

[Rebuild three published repairs without importing Mosaic](RECONSTRUCTION.md).
The standalone verifier checks exact patch bytes and can rerun input,
control, withdrawal and confirmation tests.

[Assignment transfer](ANALOGY.md) investigates a missing behavior that
no original attempt handled. Check the recorded output of 450 SQLite
examples on a real Django issue with `python3 -B bench/check_projection.py`.

[Coverage-guided recovery](EXPOSURE.md) follows a real failed agent
submission through Git, search, audit and confirmation. On three known
Django issues, more earlier submissions increased testing cost without
adding an answer. [Pytest integration](PYTEST.md) is a controlled replay
of two Boltons fixes.

[Twelve more Django issues](PARTIAL.md) yielded one adaptive answer on
the original contract. It failed a [stronger database check](CHALLENGES.md).
A [revised search](CHALLENGES.md#what-survived-the-stronger-tests)
kept one existing branch. It passed two grids of 240 database
comparisons each. A static ordering found the same repair.
On a separate failed search, [on-demand profiling](LAZY.md#fresh-native-result)
reduced the process count from 35 to 28 in fresh runs.

[Minimum conflicts](CERTIFICATES.md) test whether a different explanation
can justify the next task with fewer measurements. On 14 real issue
tables, the new procedure used 1.34% fewer simulated commands. One
SymPy issue accounted for nearly all the savings. A separate
[per-command study](CELLS.md) saved 11.86% on the same issue tables
and 1.57% without that issue. Changing the initial stopping rule means
the percentages cannot be added.

[Examples for the next worker](HANDOFF.md) checks how many measured
programs a developer must inspect to see every demonstrated gain. In 18
of 32 historical misses at least one example existed. A greedy selection
matched the verified minimum on both panels.

[Learning from unresolved runs](EXPERIENCE.md) compares cross-task
preferences against nine alternatives on controlled defects. The
[archive screen](RECURRENCE.md) finds little opportunity for exact
line reuse across different issues. [Interface propagation](PROPAGATION.md)
shows how a passing public result can be challenged and rerun on a
stronger contract.

[Narrowing a guard](GUARDS.md) compares 16 search decisions on a known
Requests issue. One prior submission passed the upstream test but missed
96 of 252 comparisons. The new rule and a single-source control with a
known location matched every comparison twice.

## Historic agent submissions

[Protocol](PROTOCOL.md) · [Eligibility and deviations](COHORT.md) ·
[Per-issue records](results/historical.jsonl) · [Revised search](results/production.jsonl)

On ten purposively chosen Django, SymPy and Requests issues, 84 eligible
archived submissions from 17 sources reduced to 69 distinct trees across
the issues. Under local independent tests **seven pools had no passing
input**. The first adaptive search reconstructed two new passing trees in
those seven. Both were development cases. It found **zero new passing
trees on the other eight issues**. This is evidence of feasibility with
a substantial generalization problem.

Each strategy first paid for the base and every distinct input. It could
try 12 more distinct proposals per issue. All choices were sealed before
grading. The table includes each strategy's unsuccessful searches.
Seconds sum the observed durations of the queries charged to that strategy,
including shared measurements. Probe time includes planning. The CPU
column counts checker processes. Independent grading includes input
checks and a fresh repeat of each accepted answer.

| Frozen search | New | Selected and passed | Rejected | No proposal passed | Queries after inputs | Probe s | Grade s | CPU s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Adaptive | 2 | 1 | 3 | 4 | 53 | 5224 | 3684 | 360 |
| Frozen initial evidence | 0 | 1 | 3 | 6 | 65 | 5984 | 3451 | 380 |
| Compatible whole patches | 1 | 1 | 3 | 5 | 47 | 5078 | 3612 | 352 |
| Repeated edit support | 0 | 1 | 3 | 6 | 4 | 3318 | 3451 | 275 |
| Sparse first | 0 | 1 | 3 | 6 | 65 | 5869 | 3451 | 380 |
| Random, seed 378 | 1 | 1 | 3 | 5 | 54 | 4842 | 3619 | 350 |
| Greedy | 1 | 1 | 3 | 5 | 65 | 5863 | 3612 | 387 |
| Crossover and mutation | 1 | 1 | 3 | 5 | 65 | 5722 | 3597 | 387 |
| Without nested inversions | 1 | 1 | 3 | 5 | 57 | 5329 | 3616 | 361 |

The archived pool's original agent spend and generation latency are
unknown. The runner was highly contended. Wall times are machine-specific
and far larger than process CPU. Provisioning and original agent cost
are outside the table. The support baseline tests one mechanism and is
not a reimplementation of PatchFusion.

A [separate exhaustive test](BOUNDS.md) gave ordinary Git merges an
oracle selector. Of 108 new clean merge results, 20 passed twice. Twelve
came from SymPy 19783 and eight came from pools with passing inputs.
No clean merge recovered Django 14315. One SymPy result varied between runs.

### What independent checks changed

* **Django 14315.** The original search needed eight proposals. A later
  replay at `3a23add` found its first candidate in one and used four
  reduction checks. The resulting patch passed 11 upstream checks twice,
  with one skip on each run. It matched 396 further reference observations.
  Each of three source-edit withdrawals failed the gate.
* **SymPy 19783.** Seeded random search succeeded on proposal one. The
  later adaptive result passed six upstream checks twice and matched all
  266 additional observations. The cheaper paired strategy passed the six
  but disagreed on 31 of the wider comparisons. The original random winner
  matched the wider comparison too. Removing either adaptive source edit
  broke the gate. See the [challenge data](results/challenge.json).
* **Requests 1921.** Three inputs passed the limited independent checks
  despite their archived unsuccessful labels. The planner selected one.
* **Django 11206.** An independently rejected answer motivated
  [new checks](refine.py) and condition exchange. The revised patch passed
  the upstream checks twice but differed on 16 of 3,744 comparisons with
  the reference. A [signed-zero regression](regression.py) produced a
  one-behavior handoff after another 24 proposals. These are diagnostic
  results and do not revise the frozen score.
* **Django 10999.** Thirteen submissions contained just two distinct
  trees. The base, both inputs and five new measurements covered all eight
  admissible combinations without a solution.

The revised search at `3a23add` tied the paired strategy with two new
solutions on the same cases. Paired used 49 additional queries against
52 for adaptive, with 365 versus 382 seconds of child CPU. Neither
establishes a universal advantage.

## Did more sources improve the same search?

The [paired expansion](EXPANSION.md) tested eight additional issues.
Six had calibrated checks and eligible attempts. All 64 distinct inputs
failed the independent suites there. Expanding from 17 to 30 archives
gave the default adaptive search zero gains at greater cost. Consensus
and additive recovered one Django repair. Crossover and mutation
recovered a different SymPy repair. Both passed upstream tests twice.
The published results keep the no-input case and failed calibration.

## Did shared edits with complementary failures generalize?

The [predeclared agreement experiment](AGREEMENT.md) followed a promising
Django case. Its rule changed no final answers on 216 controlled draws.
Across 14 known issues, adding 37 distinct trees produced just one new
first proposal. It failed. The rule remains a research comparison.

## Did delaying tests sacrifice the diagnosis?

[Replay design](DEFER.md) · [Counts](results/deferred.json) · [Bounds](../docs/algorithm.md)

On 421 ways to split the measured check tables from the ten revised and
four prospective cases, the delayed procedure preserved all measured
successes. On each of the 158 unresolved tables, it returned the same
nearest witness as full execution. The core size matched exhaustive
enumeration over check subsets.

| Strategy | Late check batches | Total calls under the two-stage model |
| --- | ---: | ---: |
| Always run both stages | 5,914 | 11,828 |
| Fail fast, fill every row after unresolved searches | 4,954 | 10,868 |
| Refine decisive rows but repeat their early checks | 4,690 | 12,090 |
| Refine decisive rows and reuse their early checks | 4,690 | 10,604 |

The first revision actually increased the number of calls. Binding prior
measurements to the new evidence removed that cost. These are modeled
stage counts over fixed measurements, not 421 independent issues or
a measured speedup. The live search can ask different questions when its
early feedback changes. Reproduce the replay with
`python3 -B -m bench.deferred`.

### What happened in a live search?

On the known Django 14631 case, both adaptive runs found distinct patches
that passed the 18-example gate twice and the 120-test forms module with
the extra file-default cases. All 14 individual inputs failed the gate.
All four searches spent 12 additional candidate queries. Deferral changed
the order of the search. The two paired searches ran out of budget.

| Method | Check processes | Full observations requested later | Search s | Independent audit s |
| --- | ---: | ---: | ---: | ---: |
| Adaptive, eager | 87 | 0 | 1,129 | 652 |
| Adaptive, deferred | 44 | 0 | 546 | 685 |
| Paired, eager | 87 | 0 | 1,424 | — |
| Paired, deferred | 78 | 15 | 1,575 | — |

The adaptive runs needed one and three proposals respectively to find a
first passing tree. Neither proved a deletion minimum. The paired method
used fewer processes but took longer with deferral. These are single
observations under varying local load. They cannot establish a general
speedup. See the [complete measurements](results/defer-live.json) and
[reproduction procedure](DEFER.md).

## Which intermediate edits can we actually recover?

In [a multilingual archive](CROSS_LANGUAGE.md), the first screen missed
intermediate diffs because the shell printed a startup warning. Accounting
for the repeated diagnostic exposed **17 distinct earlier source states**
on 10 of 56 screened failures. Four other episodes had multiple diff
strings but only one source state. The 56 selected failures cost a
reported $47.61 across 3,013 API calls. Including all 63 reported failures,
even the four without a prediction, gives $62.41 and 3,999 calls.
[Per-case data](results/multilingual.json) separates trace spans from costs.
On four selected episodes the earlier Gson edit was the one useful
recovery. It [passed the upstream JUnit class twice](CROSS_LANGUAGE.md).
Keeping snapshots alone was enough. None of the newly combined proposals
was selected and independently accepted.

A [three-issue PHP follow-up](PHP.md) found no new recovery. The
reference failed calibration on one issue. Carbon passed local checks
even in the unsuccessful submitted version, exposing a gap in the tests.

[Redis stream lag](STREAM_LAG.md#what-survived-independent-checks)
yielded a union that passed the upstream regression and matched the
reference on 76 scenarios twice. A simple merge tied it. It then
regressed on eight additional scenarios. The recorded replay isolates
a minimum two-check conflict across the eight compatible programs.

## When a fix introduces a regression

Among 145 recent failures, [nine test reports](REGRESSION_STATES.md)
showed a target fix with at least one regression. On all four Python
assignments a frozen conditional synthesis experiment produced two
answers that passed their upstream suites twice. Both failed larger
behavioral comparisons. One further answer failed reserved tests and
one task did not reproduce every archived regression.

A [coverage-based follow-up](EXPOSURE.md) recovered one of those tasks
from a single failed implementation. A full Git replay verified the
result against both the original tests and the extra comparisons.

## Recovery across agent generations

`python3 -B -m bench.relay` prepares a compact two-file checkout of Django
14315 and three real failed paths to the answer. It uses the dated
[mini-SWE-agent archive](https://github.com/SWE-bench/20260901_mini-v2.4.2_gemini-3-5-flash/tree/2f6637a2557da1f7b5f2b583ab7090a077bbeed2)
and [Agentless and MarsCode submissions](https://github.com/SWE-bench/experiments/tree/203cc8fa5b8322983445b314da7038b8b6653d5f/evaluation/verified).
The three independent stores export only source snapshots to the receiving
ledger. The check contract is local. Review the patches before following
the printed command.

The first new proposal passed. Four more measurements reduced it to a
patch matching the revised ten-issue trial's tree. The separate
[behavioral gate](relay_gate.py) rejected each input and passed the output
twice. The [record](results/relay.json) includes the recorded 31 API calls
and 92.9-second trace span of the Gemini run. Peer bundles deliberately
do not carry billing records. The other two runs lack these measurements.
Gemini supplies the same edit as an older AppMap submission, down to the
bytes. This is an integration test of a chosen combination, not a fourth
issue or a prospective model comparison.

## Later public runs

[Trajectory screen](RECENT.md) · [All counts and evaluations](results/trajectories.json)

Of 23 selected unresolved September 2026 episodes, six exposed multiple
different applicable diffs and four admitted additional trees. For the
three multi-state SymPy episodes, the search proposed an input rejected
by the corresponding upstream function each time. Enumerating **all
4 + 24 + 64 trees** yielded zero passes. The available history matters
more here than the order of experiments. A separate ten-trajectory
adapter test accounted for 447 recorded API calls. The historical zero
price field cannot establish free inference.

### A harder test of transfer

The [four-issue prospective study](TRANSFER.md) yielded **zero verified
solutions for all nine methods**. In three cases every method selected
the same input because the public checks were too weak. All 41 distinct
trees from 42 eligible submissions failed the upstream gate. Five broke
the build. The [per-issue record](results/transfer.jsonl) includes the
initial failures, hashes and costs. Adaptive spent 2,340 seconds on
probes and planning, 3,279 seconds on grading and 217 seconds of checker
CPU across the four cases.

| Issue | Eligible inputs | Adaptive outcome | Additional queries | Upstream tests on control |
| --- | ---: | --- | ---: | ---: |
| Django 14631 | 14 | Input rejected | 0 | 15 |
| Django 12406 | 10 | Input rejected | 0 | 4 |
| SymPy 14248 | 10 | Budget reached | 12 | 12 |
| SymPy 16597 | 8 | Input rejected | 0 | 4 |

One Django input printed debug output during checks. Other inputs broke
package import. The [amendment](TRANSFER.md) details the grader repairs.
An interrupted SymPy run resumed with 100 observations. All 103 probe
trees, nine search transcripts and answer choices in the final SymPy
case were checked against the frozen search before grading again.

A later [SymPy 14248 reconstruction](VISITORS.md) used structural
information from two failed submissions. The first proposal passed
seven public checks and failed an upstream assertion. The revised
versions are development results. The [offline checker](verify_visitors.py)
recounts the original rejection, all ablations and the wider grids.
Run `python3 -B -m bench.verify_visitors`.

### Why preserve the previous failure?

Django 14631 is a post hoc investigation. A pre-existing regression test
caught each apparently successful repair. When that test joined the public
checks, Mosaic combined a missing import from an OpenHands submission
with an AutoCodeRover implementation. All 120 upstream tests in the forms
module passed. A new file-upload example still showed that the default
upload was constructed twice.

One failing example became a public check for a separate search. The
original 14 submissions and the first reconstruction went back into the
pool. The first proposal combined the provider with a different partial
implementation from Amazon Q. Eleven more queries attempted to reduce
the patch. The final tree passed the 120 tests twice without skips,
matched all four file-default observations and passed a separate 18-case
check twice. That check rejected all 15 inputs. Reduction did not certify
a local minimum. The [diagnostic records](results/followups.json) retain
both stages. The outcome remains outside the frozen transfer score.

## Controlled repair programs

[Design](CONTROLLED.md) · [First transfer](results/test.jsonl) ·
[Second transfer](results/fresh.jsonl) · [Streaming](STREAM.md)

The inputs here are upstream Python functions with artificial faults.
Each of four local repair programs sees 12 public examples. Search sees
48. Another 64 disjoint examples check proposed repairs. There are no
provider charges. Times include generation, evaluation and acceptance for
the policy in question. Episode counts exceed distinct fault sets.

* In the first transfer trial 9 of 72 episodes already had a successful
  input. Adaptive reconstructed 16 of the other 63, behind greedy at 32
  and global additive scoring at 28. That motivated matched interventions.
* On six other functions, 144 episodes represented 106 fault sets. In
  28 episodes an input already solved the problem. Revised adaptive and
  paired each reconstructed 65 of the other 116, greedy 51, additive 38
  and adaptive using only final snapshots 21. All 65 adaptive answers
  matched the original function text. Paired was cheaper at 4.10 CPU
  seconds versus 5.54. The fitted search order added no solves.
* In [216 episodes](results/stream.jsonl) with workers arriving in order,
  retaining earlier measured combinations solved 150 versus 144 with
  cache-only reuse. Eight flipped to success, two to failure. Retention
  used 621 worker invocations and 4,540 measurements versus 632 and
  4,623. Waiting for all four workers solved 167 with 864 invocations.
  This comparison measures a tradeoff between coverage and worker effort.

## Priced model scheduling

[February protocol](ROUTING.md) · [485-issue results](results/routing.json) ·
[Price frontier](results/frontier.json)

Replaying a fixed history with other choices estimates a counterfactual.
The model was never rerun. In five-fold evaluation of 11 configurations,
a learned fixed sequence started with GPT-5 mini and used MiniMax after
failure at the $2 unresolved-issue preference. It recovered 108 of 212
first failures. One additional model column had 0 of 500 success flags
despite 69.6% in its metadata. The [original run](results/quarantined.json)
is retained for inspection and excluded from conclusions.

| Policy | Solved / 485 | Misses | Failed attempts | Model USD |
| --- | ---: | ---: | ---: | ---: |
| Lowest training cost alone | 273 | 212 | 212 | 23.13 |
| Highest training pass rate alone | 369 | 116 | 116 | 330.49 |
| Fixed conditional order | 381 | 104 | 316 | 44.77 |
| Reweight by observed spend | 381 | 104 | 339 | 51.33 |
| Escalation to two leaders | 397 | 88 | 403 | 279.47 |

Fixed paid for 697 attempts and 25,923 API calls. MiniMax alone solved
369 for $36.06. The fixed order spent more to solve 12 more. The archive
provides no provider latency.

### Matched retries with elapsed time

[Design](PORTFOLIO.md) · [Primary panel](results/portfolio-swe.json) ·
[Terminal](results/portfolio-terminal.json) · [Astra](results/portfolio-astra.json) ·
[Neon](results/portfolio-neon.json)

The [December export](https://github.com/garrytan/g-harness-evals/releases/tag/all-runs-v1)
made a stronger cost comparison possible. The main panel includes 1,070
attempts from five models in Pi, on 107 SWE-rebench issues from 64
repositories. Each repository stays in a single fold. A separate verifier
matched trial IDs, costs, grades and times with all five original shards
and recomputed all 4,280 primary-panel case-policy records across five
preference and scoring settings.

The table shows exact expectations over uniformly permuted attempts.
A retry never reuses the failed record. Completion requires an unflagged
on-time pass. Model USD excludes outstanding reservations. Hours sum
sequential recorded run durations, including setup or grading when
present. The main objective prices missing a solution at $10 and waiting
at $0.002 per second.

| Policy | Expected solves / 107 | Misses | Failed attempts | Model USD | Pending USD | Hours |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Highest training success | 67.50 | 39.50 | 39.50 | 254.79 | 11.74 | 29.81 |
| Retry that setup | 76.00 | 31.00 | 70.50 | 383.66 | 19.06 | 43.63 |
| Two highest in order | 77.75 | 29.25 | 68.75 | 401.73 | 13.68 | 43.70 |
| Cheap first, then a leader | 78.25 | 28.75 | 69.25 | 228.40 | 7.32 | 40.91 |
| Learned fixed plan | 66.50 | 40.50 | 40.50 | 103.75 | 0 | 27.88 |
| Use first failure duration | 72.75 | 34.25 | 54.75 | 132.49 | 0 | 31.53 |

Conditioning on time added 6.25 expected solves at higher expense and
latency than the learned fixed plan. The paired objective difference was
−$0.070 per issue, with a 95% repository bootstrap interval from −$0.426
to +$0.245. This is inconclusive. The other panels overlap in tasks and
show different directions. Keep the simpler policy as the default.

## Reproduce

Use Git and Python 3.11+. The source tree includes pinned manifests and
compact observations. Raw third-party source and trajectories stay local
under the ignored `work/` directory. Source downloads require network
access. Use the same working directory throughout a study.

For the priced panels, no candidate execution is needed.

```sh
python3 -B -m bench.route_study
python3 -B bench/verify_routing.py
python3 -B -m bench.frontier
python3 -B -m bench.portfolio
python3 -B bench/verify_portfolio.py
```

Other commands can execute third-party project code and submitted patches.
Review them first and use a disposable, restricted environment without
credentials. The native replays used Python 3.11 for most tasks and Python
3.9 for older packages, on macOS, with the sources listed in [deps.json](deps.json).
The compact dependency layer uses UTC and the selected tests only. It is
unsuitable for a general Django installation.

```sh
export MOSAIC_BENCH_PYTHON="$(command -v python3.11)"
export MOSAIC_LEGACY_PYTHON="$(command -v python3.9)"
python3 -B -m bench.deps
python3 -B -m bench.sources
python3 -B -m bench.native
python3 -B -m bench.traces
python3 -B -m bench.showcase
```

Use a separate checkout of the pinned revision to reproduce an older
search. Run from the checkout root. Share the absolute `MOSAIC_BENCH_DATA`
directory for inputs and use different output directories for each policy
revision. Preserve the Git history for the grader corrections.

| Run | Revision | Command or procedure |
| --- | --- | --- |
| Historical | `f74383e` | `python3 -B -m bench.study --output "$MOSAIC_BENCH_DATA/historical"`. For 1921 and 14531 overlay `bench/native.py` and `bench/oracle.py` from `4aa9271` and grade in a new directory. |
| Production replay | `3a23add` | `python3 -B -m bench.study --reduce --methods adaptive paired additive greedy whole` |
| Controlled | `728154e` then `5ddbd8e` | `python3 -B -m bench.controlled train` followed by `test` on the first revision or `fresh` on the second. Use a fresh `--out` for each pair. |
| Trajectory ceiling | `e26ab21` | `python3 -B -m bench.screen` and `python3 -B -m bench.recent` |
| Four-issue transfer | `fdef1a7` and `fe0b599` | See [frozen inputs and grader amendments](TRANSFER.md). Use `fe2af43` for the repaired grader. |
| Forms follow-up | `a5291db` and later | Run `python3 -B -m bench.forms`. Use `bench.forms_audit` on the emitted patch, then `bench.forms_retest` with the trial directory. |
| Streaming | `389f650` | `python3 -B -m bench.stream` in a fresh data directory |
| Matched retries | `7f3b04f` | `python3 -B -m bench.portfolio`. Use the current verifier. |

For historical data `trace` lists indexes into the issue's sorted
`probes` array, in evaluation order. `answer` is an index into the same
array or null. `gates` is keyed by editable-tree digest. The trial
manifests include the per-method charge under the shared measurements.
Exact durations and log hashes can vary across environments.
