# Look for agent runs that fixed the bug and broke another behavior

[Patch-Conditioned Regression Recovery](https://arxiv.org/abs/2612.41320)
studies 67 such states with separate recovery runs. Its released dataset
was inaccessible here at the time (HTTP 403). A [later experiment](PCRR.md)
uses the pinned release. The study below uses different inputs and
answers a narrower question.

In two public September 2026 archives, how often do the *published test
reports* for unsuccessful terminal patches show a complete target fix and
an observed regression? Retain all [145 reported failures](regression-states.json)
from both snapshots, including missing reports. Earlier work here already
examined predictions, some per-case results and selected trajectories from
these archives. This is a descriptive audit of an existing population.

Require an applied patch, no infrastructure failure, at least one passing
target test, zero failing target tests and at least one failing regression
test. Check consistency with the reported issue outcome. Separate missing
or incomplete evidence. Report failures of both kinds as a different
category. Keep per-issue calls and prices when available.

The classification cannot by itself establish a regression. Check the
unchanged base and the submitted tree in the same environment before
claiming an observed break. Where executable, use the original test
contract as development feedback for a repair experiment. Measure
a second, withheld set separately. Do not substitute a public test score
for an independent result or describe an archive replay as a direct
comparison with the cited study.

## Report audit

[All 145 rows](results/regression-states.json) are reproducible with
`python3 -B -m bench.regression_states`. The program checks every available
report against its Git blob ID. These are public terminal predictions,
not a count of all intermediate states. The archives contain rows for
441 Verified tasks and 264 Multilingual tasks. A benchmark task with no
published outcome is outside these denominators.

| Unsuccessful episode | Verified | Multilingual |
| --- | ---: | ---: |
| Failure in target tests only | 72 | 44 |
| Failure in both groups | 5 | 7 |
| All target tests green with a regression | 4 | 5 |
| Did not apply | 1 | 1 |
| Missing report | 0 | 6 |
| **Failures** | **82** | **63** |

Four Django issues account for all four Verified states. The other five
are Lucene 13704, Ruff 15309, Caddy 6115, Fluentd 3640 and Terraform 35543.
Across all failures the labels report 4,405 and 3,999 calls respectively.
The nine selected states used 218 and 344 of those calls. The Multilingual
labels report $62.41 in total and $6.54 on these five states. Verified
has no equivalent price field. These are outcomes for a single model and
harness in two selected archives. No inference was used to classify them.

## Test a repair hypothesis on all four Python cases

Django 11885, 14170, 16560 and 16950 are the entire Python subset selected
by the rule above. Keep every assignment and identify unsupported cases.
At design time their identities, test counts and statuses were known.
Any earlier archive screens using their patches must be disclosed.
Use the same submitted terminal version in all arms. Study the effect of
other submissions or retained revisions only in separate analyses.

1. Check Git application to the pinned base. Require a working environment,
   an unchanged base and the submitted version with opposing outcomes
   on the target tests and the regressions. Only ship code changes. Record
   edits outside the production tree separately. A test edit cannot count
   as recovery.
2. Use the failing target tests of the base and failing regression tests
   of the submission as the public contract. Reserve previously green
   tests for a second check. Keep upstream fix code out of search and
   proposal design. Freeze all decisions on the public contract before
   inspecting any reserved result for a new tree.
3. Try a different form of composition. Record simple predicates about
   runtime values at existing and changed code. For tests preferring
   opposite versions, propose a condition routing between the two local
   implementations. Rank by separation of the two sets of executions.
   Avoid test IDs, call stack predicates and literal matching to examples.
   Compare with ordinary adaptive search, deterministic reduction and
   crossover with mutation. Use seed 378, 12 new distinct candidates per
   arm including any reduction. Report all additional profiling costs.
4. Grade nominated trees with the full available contract including the
   reserved tests. Apply each accepted patch with Git and test again.
   Distinguish behavioral preservation from independent evidence of
   generalization. Keep original reported calls, known costs, search and
   grading costs, failures, rejected answers and exclusions. No recovery
   arm may use an agent or inference.

The motivating precedents include [Relifix](https://www.shinhwei.com/relifix.pdf)
for regression repair across versions and [Nopol](https://arxiv.org/abs/1811.04211)
for execution-based conditional synthesis. The experiment tests whether
two observed versions provide useful supervision about where each one
should still run. Predicates inferred from finitely many tests can
overfit. Any untested generalization remains a hypothesis.

### Frozen routing proposal

[The experiment](partition.py) aligns statements inside top-level
functions and methods with identical signatures. For each differing
region, observe a bounded sample of up to 128 line events per test and
version. Keep which outcomes of a small predicate vocabulary occurred,
including when both occur. The vocabulary includes identity with None,
simple scalar properties and types, and the names of classes already
declared in both modules. No input strings or test names can become
constants in a condition.

For each predicate and orientation, keep it only when every observed
test preferring the earlier implementation encountered its route there,
and every observed test preferring the new implementation encountered
the opposite route there. At least one test on each side must reach the
site. Prefer more tests with unambiguous routing, then fewer with mixed
evidence and shorter proposed changes. A test that never reached the
region provides no routing signal. An unobserved execution can still
fail. Run each candidate without the profiler. No inference is involved.

This rule was frozen after knowing paths, sizes, issue identities, the
reported pass/fail test names and part of the upstream test metadata,
before inspecting the proposed implementation bodies in this experiment.
Use the two public sides for profiling only. A separate profiling run
must reproduce its public verdicts. Charge it to the routing method.

## What happened

**Two candidates passed the reserved upstream tests. Both failed further
checks.** The runtime method made one proposal per calibrated issue. The
alternatives found no public passes. The new method remains an experiment.

| Issue | Public / full tests | Outcome on the archived contract | Additional comparison |
| --- | ---: | --- | --- |
| 11885 | 3 / 44 | Four reserved tests failed | No further check |
| 14170 | 12 / 79 | Calibration mismatch | No search |
| 16560 | 9 / 74 | Passed twice | Differed on 36 of 600 inputs |
| 16950 | 2 / 7 | Passed twice | Differed on 24 of 180 inputs |

[Decisions, check outcomes and costs](results/partition.jsonl) and
[repeated differential checks](results/partition-challenge.json) cover
all assignments. Several reported descriptions map to more than one
Django test. We ran every matching test ID.

* For 11885, the merged block assumed a local variable was available
  on the paths taken during profiling. That rule failed four other
  deletion tests.
* For 14170 the submitted change passed both target tests and broke
  six individual tests here. The archive reports nine failing
  regression **descriptions**. We required the exact same labels,
  so the run stopped at calibration. Those four observations cost
  143.8 seconds and 7.1 CPU seconds. Set up Django's deprecation-warning
  behavior for 16560 and use the system time zone files to supply the
  index absent from the pinned pytz source on 14170. These environment
  fixes preceded the measured searches.
* For 16560, the guard distinguished a single field from other field
  counts. The recovered code lost the custom violation code on expression
  constraints. The submitted agent patch actually matched the reference
  on the entire extra grid. That grid, in turn, missed the submitted
  regression on the original suite.
* For 16950, the profile chose the size of a keyword dictionary.
  It preserved a generated alternate key on an unbound form where the
  upstream implementation cleared it. Other differences included
  the initial value in a bound form. The base differed on only 16
  comparisons, the submitted patch on 96 and the recovery on 24.

The two larger grids were written after observing the search decisions.
They compare behaviors to the original project fix and repeat both the
reference and candidate. The extra checks took 377.0 seconds. They do
not enter the search or the table below.

### Costs on the three matched cases

| Method | Proposals | Public / profile / grade calls | Unknown | Public + planning s | Profile s | Grade s | Child CPU s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Adaptive | 14 | 20 / 0 / 6 | 1 | 487 | 0 | 240 | 36 |
| Crossover and mutation | 14 | 20 / 0 / 6 | 5 | 475 | 0 | 240 | 34 |
| Target-preserving reduction | 14 | 20 / 0 / 6 | 3 | 471 | 0 | 240 | 35 |
| Runtime partition | 3 | 9 / 6 / 11 | 0 | 261 | 219 | 414 | 41 |

Times sum the observed charges, counting shared queries for each method.
They exclude provisioning and checkout creation. Nine 16560 comparison
probes terminated with syntax, name or type errors. Their outcomes count
as unknown. No extra inference was used. The four original episodes had
218 model calls. Observed spans were 243, 102, 176 and 1,190 seconds in
issue order. The cost fields contained zeros without supporting prices.
Treat original spend and end-to-end dollar cost as unknown.

### Reproduce

Use the [native setup](README.md#reproduce) and the frozen
[runner](https://github.com/nazeeh111/Mosaic/tree/88c1453).
Run `python3 -B -m bench.regression_states` and
`python3 -B -m bench.partition_study fetch` first. Inspect the
submissions, dependencies and test patches. Use a disposable environment
without credentials. Execute each issue separately so one calibration
failure cannot stop the others.

```sh
python3 -B -m bench.partition_study run 11885
python3 -B -m bench.partition_study run 16560
python3 -B -m bench.partition_study run 16950
python3 -B -m bench.partition_study run 14170
```

The last command stopped with a control mismatch locally. Keep the
measurement directory. On the current revision, use the same absolute
`MOSAIC_BENCH_DATA` and run `python3 -B -m bench.partition_evidence`
to verify the charges, frozen decisions and Git patch hashes. Run
`python3 -B -m bench.partition_challenge` to reproduce the follow-up.
Neither the conditional generator nor these project-specific drivers
are installed in the Mosaic CLI.
