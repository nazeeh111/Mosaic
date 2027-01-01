# How much can one failed assertion tell us?

A service produces a record. One test compares it with the expected
record. Several submissions disagree with different parts of it. Can
Mosaic recover the complete record without splitting the test by hand?

## Development and prior evidence

The initial rule [splits edits](../docs/algorithm.md#one-equality-many-positions)
that the worker versions never distinguished. This works on constructed
independent effects. A private exploratory replay of the public portion
of the [nine-function study](LEARNED_ORDER.md) exposed a limitation.
Among 191 failed pools the initial rule and the one-bit baseline each
restored two functions in eight attempts. The earlier planner with 48
separate outcomes restored 69. Several changes can affect the same
output, and a value can improve without ever matching.

We tried fifteen variations on those development cases, including votes,
joint moves, single edits, binary and quantized distances. We retained
the existing [paired distance rule](../mosaic/distance.py) as a fallback
for overlapping effects. In that exploratory replay the combination
restored 95 original files byte for byte. The earlier custom checker
with separate distances restored 97. These development counts are
author-reported. The following experiment uses different functions.

## Frozen transfer design

The [input generator](record_inputs.py) pins ten files in
[CPython 3.14.7](https://github.com/python/cpython/tree/v3.14.7/Lib).
We inspected source, potential mutations, test names and the number of
eligible changes before running the comparison. These ten functions
were absent from the earlier studies. Other functions from the same
project, including `colorsys`, have appeared before.

| Module | Function | Eligible changes |
| --- | --- | ---: |
| calendar | timegm | 5 |
| statistics | quantiles | 10 |
| colorsys | rgb_to_hls | 10 |
| heapq | nsmallest | 4 |
| difflib | _format_range_context | 5 |
| fractions | _round_to_exponent | 5 |
| ntpath | join | 9 |
| pydoc | cram | 4 |
| pprint | _wrap_bytes_repr | 6 |
| enum | _is_sunder | 4 |

Keep the twelve draws 412101 through 412112 on each function. Draw
three or four faults, capped at one fewer than the number of eligible
sites. Each allowed token change affects at least one of the 48 public
cases when applied alone to the original. Draws can repeat a source.
All four [scripted workers](kernels.py) pursue twelve public inputs
apiece. Record every proposed edit, including those immediately undone.

The [driver](record_study.py) asks for the entire ordered list of 48
outcomes in a single equality. Each outcome holds the return value or
an error category for a bounded set of exceptions. Only the original
reference supplies expectations. The in-process driver calls the same
comparison helper as the Python test adapters. It bypasses discovery,
individual test processes and Git transport. Separate integration tests
exercise both adapters. No model is used in generation, recovery or
grading. Inference cost is zero. Local machine cost is unpriced.

* Keep all draws. Set aside pools with any original public success
  when counting recoveries. Use eight additional distinct trials and
  stop on the first complete pass. Leave reduction off.
* Give **record** the same equality and use both position agreement
  and bounded disagreement. **Binary** receives the same positions
  with every nonzero difference reduced to one. **Pass** sees only
  the verdict. **Tips** uses the record strategy on the four final
  worker states. The other arms have all recorded states.
* Give whole-program unions, greedy search, evolution, paired edits
  and adaptive search all 48 separate verdicts. Give **distance** an
  additional custom distance for each of those examples. This is the
  strongest comparator in the earlier nine-function study.
* Seal every public decision before drawing the next 64 examples per
  function. Reconstruct programs using changed lines independently
  of the solver. Verify every public measurement. Test public passes
  on the 64 reserved examples. Repeat selections and failed witnesses.
  Report wrong selections, misses, exact source restorations, timing
  and test counts. Count a multi-worker result only if no single
  history supplies every selected edit.
* Include worker generation, all search measurements, reconstruction
  and verification. Methods share the original draws and verification
  work. Rotate search order. Report wall and CPU time separately.

This is controlled fault injection on real code. The workers have a
limited vocabulary and part of the reference behavior. A public pass
can still fail elsewhere. These draws cannot estimate the performance
of model agents on issue trackers.

## Public choices before the additional checks

The [public choices](results/records-search.json.gz) have canonical hash
`5dc0d0a2101f047ffd10055b6e8a8312d6635544d121beaddb89e451c9f5c676`.
Forty draws included a passing input. The other 80 had 979 worker
programs counted within pools. Record and custom distance nominated
answers for the same 61 of 80. Binary reached 47. Pass reached 16.
Tips reached 11. **All 357 record proposals used the paired fallback.**
No benefit of independent splitting is established here. Public choices
still require verification.

## Results

**61 of 80 failed pools recovered (76.25%).** Each of those programs
matched the pinned function byte for byte. Each passed 48 public examples
and 64 reserved examples twice. In 15 of the 61, no one worker's entire
history supplied every selected edit. The other 40 draws had an existing
answer and stay outside the recovery rate.

With only a pass bit, the identical search recovered 16. Giving the
planner agreement at each position raised this to 47. Keeping just the
worker tips recovered 11. The strongest comparator used a purpose-built
checker reporting a separate distance for every example. It solved the
same 61, spent one fewer trial and took less time. The practical gain
here is getting similar guidance from the failed assertion.

| Method | Recovered | Missed | On first try | Multi-worker | Trials | Search evaluations | Wall s | CPU s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Record | 61 | 19 | 22 | 15 | 357 | 1,887 | 348.73 | 7.44 |
| Binary positions | 47 | 33 | 15 | 14 | 429 | 1,959 | 352.99 | 7.52 |
| Pass bit | 16 | 64 | 0 | 0 | 598 | 2,128 | 260.52 | 6.02 |
| Worker tips | 11 | 69 | 7 | 6 | 399 | 812 | 185.66 | 4.80 |
| Whole unions | 20 | 60 | 0 | 2 | 587 | 2,117 | 235.71 | 5.58 |
| Greedy | 44 | 36 | 5 | 10 | 461 | 1,991 | 226.81 | 5.35 |
| Evolution | 25 | 55 | 8 | 5 | 540 | 2,070 | 224.39 | 5.44 |
| Paired | 49 | 31 | 15 | 14 | 422 | 1,952 | 221.05 | 5.29 |
| Adaptive | 49 | 31 | 15 | 14 | 422 | 1,952 | 236.27 | 5.62 |
| Custom distance | 61 | 19 | 23 | 15 | 356 | 1,886 | 237.06 | 5.69 |

Trials count new proposals on the 80 failed pools. Search evaluations
count all programs actually requested over all 120 draws including
bases and distinct inputs. Each policy pays for generation, its own
search, reconstruction, and verification of every program it measured,
including repeats when any policy selected that program or witness.
The [verification file](results/records-grade.json.gz) binds those
measurements to the public search. The shared physical runs took
1,061.39 wall seconds and 22.62 CPU seconds for search, then 182.24
wall seconds and 4.18 CPU seconds for verification by the host time
utility. The host was heavily shared. These timings do not predict
interactive latency on another system.

Repeated draws matter. Counting only the first failed pool per distinct
faulty source, record and custom distance each solved 49 of 66. The
adaptive comparison solved 39. Against adaptive, record gained 13
and lost one over all 80. No draw on `heapq` required recovery.
On `statistics` record solved just 2 of 11 failed pools.

## What was still possible?

After grading, [enumerate](record_misses.py) every permitted selection of
whole changed lines for all 19 record misses. Of the [7,264 combinations
counted within pools](results/records-misses.json.gz), nine pools contained
the exact answer. Each of the other ten lacked even a public pass. In
six of those ten, search already visited a program matching the largest
attainable number of positions. In four it missed that optimum too.

| Module | Misses | Exact answer present | No public solution |
| --- | ---: | ---: | ---: |
| colorsys | 3 | 0 | 3 |
| difflib | 3 | 3 | 0 |
| ntpath | 4 | 2 | 2 |
| statistics | 9 | 4 | 5 |

Enumeration took a further 214.73 wall and 4.32 CPU seconds. Its results
cannot change the nominations or justify any claim outside the recorded
line alternatives. Neither the benchmark nor its verifier establishes
performance on naturally occurring model failures.

## Reproduction

To check the published records without running submitted code, use
Python 3.11 or later.

```sh
python3 -B -m bench.verify_records
python3 -B -m bench.record_misses
```

For fresh execution use an unmodified CPython 3.14.7 installation and the
[frozen code](https://github.com/nazeeh111/Mosaic/tree/ca3fd6f69b6ef23931baaa6de16fae4b923ca429).
This executes the listed standard-library functions and their bounded
operator substitutions. Review those inputs first. Choose a new folder.
Save the public hash before grading. The driver checks completed rows
and their code identity on resume.

```sh
python3 -B -m bench.record_study work/records
python3 -B -m bench.record_study work/records --public work/records/records-search.json.gz
```

In the current checkout verify those two files with
`python3 -B -m bench.verify_records --public work/records/records-search.json.gz --grade work/records/records-grade.json.gz`.
Use `python3 -B -m bench.record_misses --run work/diagnostic.json.gz` to
recompute the diagnostic against the published public choices. Timings
and file digests can differ. The offline accounting checks masks, task
coverage, pass decisions and the two records' linkage. It cannot prove
the programs ran. The native grade regenerates each history, reconstructs
lines and executes the checks independently of token-based edit extraction.

## Installed Git replay

The [driver](record_replay.py) and [receipts](results/records-native.json.gz)
exercise a wheel built at `4982068` in a fresh environment. After grading,
we chose both multi-worker successes that the separate adaptive checks
missed and the first attainable miss from the same statistics module.
Each fixture keeps the full pinned library file in a disposable Git
repository. Four branches record 24 commits, including repeated and
abandoned versions. A single committed `unittest` equality drives rescue.
Each successful result must apply with Git, reproduce the original **entire
module** and pass a separate class of CPython tests twice.

| Function and draw | Upstream base | Result at eight proposals | Rescue test processes | Overall wall / CPU s |
| --- | --- | --- | ---: | ---: |
| `rgb_to_hls` 412107 | 5 passed, 1 failed, 2 errors | Found on trial 6. `ColorsysTest` 8/8 twice | 25 | 167.58 / 7.30 |
| `quantiles` 412102 | 1 failed, 4 errors | Found on trial 3. `TestQuantiles` 5/5 twice | 22 | 222.32 / 8.42 |
| `quantiles` 412104 | 1 passed, 4 failed | No solution. Fresh handoff replay matched the 44 remaining differences | 29 | 271.83 / 10.19 |

Rescue charges discovery, the initial pool, new trials, deletion
checks and confirmations. The overall clocks add repository construction,
upstream tests and handoff reproduction as applicable. The native fixture
includes the original CPython tests only in the separate checks. It is a
selected integration test on known results. No generalization estimate
comes from these three cases.

In a fresh CPython 3.14.7 environment with its `test` package and Mosaic
installed from this checkout, run

```sh
python3 -B -m bench.record_replay work/records-native
```

Use a new destination. Add `--case statistics-412104` for the miss alone.

### Focusing the missed comparison

A later installed build replayed the same `statistics-412104` branches
with the [position objective](../docs/usage.md#test-the-next-small-change).
The witness reduced the disagreement from 48 to 44 examples. Position 1
still differed on all 26 comparable programs, so a single position was
a minimum conflict on those observations. Rechecking the witness twice
kept the objective unmet. The unmodified reference module, supplied as
a positive control, passed twice. Those rechecks are a development test.
The search still counts as a miss.

## Using the upstream tests during search

The aggregate record above supplies unusually detailed feedback.
What happens if a developer simply points Mosaic at the relevant
standard library test class? On two of these same three known cases,
ordinary discovery stops at a source exception. The first has two
divisions by zero. The second raises four instances of the module's
`StatisticsError`. The third has assertion failures alone at the base.

The [opt-in adapter](../docs/usage.md#when-a-test-crashes-inside-the-code-under-repair)
lets those tests fail visibly without changing the test bodies. The
module-specific exception rule was added after encountering the
statistics failure. This is a development check. All three results
from the installed build match a prior run from the working source.

| Task | New trials out of eight | Processes in rescue | Result | Rescue seconds | Full elapsed / CPU seconds |
| --- | ---: | ---: | --- | ---: | ---: |
| `rgb_to_hls` 412107 | 8 | 25 | Two methods still failing, reproduced | 145.28 | 169.40 / 6.45 |
| `quantiles` 412102 | 5 | 22 | Exact upstream file, all five methods passed twice more | 323.64 | 373.45 / 11.61 |
| `quantiles` 412104 | 8 | 29 | Three methods still failing, reproduced | 371.12 | 413.25 / 13.87 |

The single win used edits from more than one worker. The class used
to choose the patch was run again in fresh processes. These repeats
check reproducibility. The upstream source digest is the separate
correctness check. The first case is a regression relative to the
richer equality at the same budget. No inference was used. The full
times include constructing the Git histories, checking the base,
search, audit and either reproducing the handoff or applying and
testing the patch again on the same loaded host.

Inspect [the measurements](results/records-upstream.json.gz) or
rerun the three jobs with the installed checkout on CPython 3.14.7.

```sh
python3 -B -m bench.record_replay work/records-upstream --upstream
```
