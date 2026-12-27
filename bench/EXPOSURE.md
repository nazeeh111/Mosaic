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
