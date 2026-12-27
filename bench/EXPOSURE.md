# Can a failed program tell us which edits to keep?

[Runtime partitioning](REGRESSION_STATES.md) proposed two guards that
passed the archived test suites and failed additional inputs. This
motivates a more conservative experiment. Reuse only source edits
already made. Move them between versions according to the sets of tests
that executed the changed regions.

Two programs A and B pass different checks. Let L be the checks only A
passes and R those only B passes. For each local change, find its span in
**both** versions, including line shifts from previous edits. Pool the
checks reaching the two spans. Transfer A's choice to B if L reaches
the region and R never does. Reverse the direction under the opposite
condition. Leave regions reached by both or by neither unchanged.
Test the combined transfer and alternatives grouped by the same evidence.

This is a heuristic. A test can depend on a definition executed before
the test started, a worker in another thread, or a branch it never reached.
A differing region can affect line coverage elsewhere. Do not prune any
part of the solution space from a missing hit. Keep the outcome and
the profile separate. Require an uninstrumented replay of proposals.

The starting cases are the three calibrated episodes from the previous
experiment. Reuse the sealed controls, collect two new public profiles and
require the same verdicts. Score the proposals up to a maximum of twelve,
with no fallback. Keep abstentions. Compare original and new solutions
under the archived tests and the additional grids. All three issues,
including the broader counterexamples and two upstream implementations,
were known when this rule was designed. These are development data.

For a separate test, expand to the 30 earlier archives on these same
three tasks. Use the same paths including all earlier files in scope.
Require a nonempty applicable complete patch, the same exclusion rules
as [the original study](EXPANSION.md), plus the later Gemini terminal in
every pool. Retain all exclusions. Seal decisions before reading any new
full-suite comparison. Order public tests by stable ID. Compare adaptive,
paired, additive, crossover and mutation, consensus and this rule using
seed 378 and twelve new distinct trees. Apply no reduction. Charge a
separate public profiling call per version to the new rule. Use the first
passing public candidate from each method, trace every miss, confirm
acceptances with fresh independent checkouts. Distinguish a passing
input from a new program. The pools are new. The issues are familiar.

Related work includes [dynamic refinement for semantic history slicing](https://liyiweb.com/files/Li2016PSH.pdf)
and [regression test selection during patch validation](https://arxiv.org/abs/2105.07311).
Here the role of execution data is to choose which program to build,
with full independent checks still required.

### Follow-up on incomplete grades

The first enlarged trial on 16560 had six ungraded submitted trees.
Twelve other input trees, including the later Gemini submission, each
failed at least one test. The coverage proposal passed all 74 mapped
tests in two processes and matched all 600 extra comparisons. Keep that
trial's incomplete-pool classification.

Replay the six unavailable inputs, with the nominated patch as a
setup control, twice from freshly extracted upstream test checkouts.
Verify every Git application. Record launch and build errors separately.
An exception counts toward a reproducible source failure only if
the error category agrees across attempts, both candidate controls
pass, and the traceback identifies one of the editable files. Inspect
the actual cause as well. A timeout, missing dependency or inconsistent
result leaves that attempt ungraded. No model calls or new search.

## Reproduce a recovery from a real Git commit

A [Gemini 3.5 Flash episode](https://github.com/SWE-bench/20260901_mini-v2.4.2_gemini-3-5-flash/tree/2f6637a2557da1f7b5f2b583ab7090a077bbeed2/logs/django__django-16560)
changed three files to support custom validation codes in Django.
That fixed eight target tests and broke an existing uniqueness error.
A captured Git diff and the final submission were the same implementation.
There was no earlier solution to select.

[The direct CLI replay](results/live-repair.json) started from
[Django commit 51c9bb7](https://github.com/django/django/tree/51c9bb7cd16081133af4f0ab6d06572660309730).
Mosaic restored five of the 31 original edit operations in the affected
region to their base version. It kept the rest of the submission.
The exported patch was different from the base and the submitted patch.
The first proposal passed. The offline auditor reconstructed the decision.

| Tree | Search checks | Full mapped Django tests | Additional comparisons |
| --- | ---: | ---: | ---: |
| Original checkout | 1 / 9 | 66 / 74 | 150 / 600 |
| Gemini submission | 8 / 9 | 73 / 74 | 600 / 600 |
| Recovered | 9 / 9 | 74 / 74 twice | 600 / 600 twice |

The nine search checks are included in the 74. The 600 observations
exercise fields, expressions, conditions, check constraints, codes and
messages. They were already known during method development. The
[reference fixture](partition_edges.py) evaluates the complete grid.
The gate bundles its digest as one additional Boolean, explaining the
75 checks in the certification receipt. PostgreSQL was outside this
SQLite run. This is evidence on a known issue, with independent executable
validation and no blind generalization claim.

The original episode reports 40 calls with a 175.6 second observed span.
Its zero price field has no supporting price information. Original and
total inference cost in dollars remain unknown. Recovery used **zero
additional model calls**. Seven test processes included two profiles,
the base and donor, one proposal and two uninstrumented confirmations.
The CLI prepared 3,576 tracked files including the upstream test modules.

| Local command | Wall seconds |
| --- | ---: |
| Init | 32.2 |
| Ingest | 25.1 |
| Recover | 739.5 |
| Audit | 39.1 |
| Certify | 796.0 |
| Total, excluding downloads and original generation | 1,631.9 |

Wall time includes high host contention. The measured engine time within
the recovery command was 712.2 seconds. The default full checkout originally
rejected symlinks in Django's documentation. An initial scoped checkout
omitted the second upstream test fixture, causing Git application to fail.
The published recipe includes both fixtures without copying the documentation.

### Run locally

Use Python 3.11, Git and a disposable environment with trusted inputs.
Start from the repository root. Download and verify the public files.

```sh
export MOSAIC_BENCH_PYTHON="$(command -v python3.11)"
python3 -B -m bench.deps
python3 -B -m bench.live_repair fetch
```

Inspect the printed source patch and test patch, the downloaded trace,
the [contract runner](live_contract.py) and dependencies before executing
any patch. This example executes the archived submitted code. Keep all
credentials out of its environment. The next command runs the CLI,
retains its ledger, exports the patch, audits it and tests it under the
separate gate.

```sh
python3 -B -m bench.live_repair run
```

Read `work/live-repair/summary.json` and the printed patch path. The
[orchestrator](live_repair.py) reuses a finished run in that directory.
Supply a new `--root` on both commands for an independent repeat.
An existing Django Git repository with this commit can be supplied via
`--repo` on both commands. The original run used a shallow repository
containing the pinned commit.

### Supplemental input grades

[Two more checkout trials](results/input-retests.json) each passed all
74 tests on the recovered bytes. The six ungraded submissions each
raised a reproducible exception before the full suite could execute.
The checker recognized one syntax error, one missing name and two
attribute errors. Two others raised ValueError during unique-constraint
construction. Their retest verdicts remain unknown under the classifier.
These are separate from the confirmed single-submission result.

## Measured cost of adding earlier submissions

The [complete public records](results/exposure.jsonl) contain all three
calibrated Django cases. Every original search and every enlarged search
used the same issue-specific public tests as the earlier experiment.
The [standalone checker](verify_transfer.py) recomputes the first pass,
charges and grades from the per-tree observations.

| Issue | Eligible older patches / 30 | Distinct inputs with September | Failing / ungraded full inputs | Transfer, September only | Transfer, enlarged |
| --- | ---: | ---: | ---: | --- | --- |
| 16560 | 17 | 18 | 12 / 6 | Passed on 1 | Same patch on 5 |
| 16950 | 8 | 8 | 8 / 0 | Abstained | Abstained |
| 11885 | 16 | 17 | 17 / 0 | Abstained | Abstained |

The single-submission search produced **one new passing tree in three
assignments**. Enlarging the pool added no passing tree. On 16560 the
answer passed the mapped tests, a second Git application and the 600
comparisons. With six ungraded inputs the larger pool earns **zero**
confirmed recoveries from exclusively failed inputs. The other five
methods returned no public pass. These are development results. The
[separate twelve-issue trial](PARTIAL.md) uses different assignments.

| Arm | New trees | Public probes | Unavailable probes | Profiles | Full runs | Wall seconds | Child CPU seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Transfer, September only | 1 | 7 | 0 | 6 | 8 | 912.9 | 36.6 |
| Adaptive, enlarged | 36 | 82 | 17 | 0 | 46 | 6,951.1 | 257.1 |
| Additive, enlarged | 36 | 82 | 18 | 0 | 46 | 7,077.6 | 253.1 |
| Consensus, enlarged | 15 | 61 | 12 | 0 | 46 | 5,927.8 | 216.6 |
| Crossover and mutation, enlarged | 36 | 82 | 12 | 0 | 46 | 7,125.4 | 260.2 |
| Paired, enlarged | 36 | 82 | 10 | 0 | 46 | 7,023.0 | 258.8 |
| Transfer, enlarged | 5 | 51 | 7 | 46 | 48 | 7,825.5 | 292.0 |

Each arm pays for the base, original inputs, failed searches, profiles
and independent grades, including shared and inherited measurements.
Wall totals include planner time and exclude provisioning and fixture
extraction. Host contention varied. Each accepted transfer also incurred
a supplemental 71.0 wall seconds and 2.0 CPU seconds for the grid, shared
between the identical answers. The three September attempts used 185
model calls over 1,608.6 summed observed seconds. Earlier generation
times and all-in dollar costs are unknown. Recovery used no inference.

**Collecting all profiles cost more than testing the extra proposals.**
Abstention doesn't refund an instrumented run. This is a reason to keep
profiling optional and to test ways of skipping unnecessary profiles.

### Verify or rerun

Check the receipts from the repository root with no dependencies.

```sh
python3 -B bench/verify_transfer.py
```

For new executions use the [native setup](README.md#reproduce),
[archived report audit](REGRESSION_STATES.md#reproduce) and
[expanded prediction cache](EXPANSION.md#calibration-and-replay).
Set the same absolute `MOSAIC_BENCH_DATA` across revisions. Use the
[frozen runner](https://github.com/nazeeh111/Mosaic/tree/8e7eee9)
for all three steps below. The runner imports previously measured base
and September controls from `bench/results/partition.jsonl`. Inspect
the fetched patches before running in a disposable environment.

```sh
python3 -B -m bench.exposure fetch
python3 -B -m bench.exposure run
python3 -B -m bench.exposure evidence
```

The last step writes `influence/summary.jsonl` under the data directory.
Timings can differ even on the same host.
