# Do partial successes transfer to other Django issues?

## Registered experiment

Two related questions guide this study. Can an observed change in what
a test executes help choose which edits to transfer? What fraction of
partial agent solutions on different issues can a conservative search
actually turn into a working patch?

The starting population is the [September Verified report audit](REGRESSION_STATES.md).
Take all Django episodes where some target tests passed and some failed.
Exclude issues assigned to the previous historical, transfer or expansion
studies, and the two cases already downloaded for detailed trajectory
screening (10973 and 13794). Keep the remaining twelve without
replacement.

| Case | Calls | Green / red targets | Previously green labels |
| --- | ---: | ---: | ---: |
| 11400 | 55 | 4 / 2 | 58 |
| 11477 | 47 | 1 / 2 | 151 |
| 11820 | 28 | 1 / 1 | 61 |
| 13195 | 43 | 4 / 1 | 382 |
| 13212 | 47 | 3 / 2 | 2 |
| 13406 | 66 | 1 / 2 | 32 |
| 13512 | 33 | 1 / 2 | 32 |
| 14140 | 28 | 2 / 2 | 199 |
| 15022 | 89 | 2 / 1 | 56 |
| 15563 | 51 | 1 / 1 | 29 |
| 15629 | 103 | 1 / 1 | 115 |
| 16263 | 121 | 2 / 1 | 100 |

These are public historical data, selected by test status on one agent.
This is a new replay, with known outcome counts and previously available
metadata. It is not a contamination-free model evaluation.

## Design

* Pin the published Gemini 3.5 Flash submission, its trajectory, the
  Django base, and the upstream test patch. Only regular existing
  production Python files in `django/` are eligible. Exclude patches
  with test changes, file operations or other files. Use at most four
  distinct changed paths in the September submission. Retain the exact
  same file scope for all 30 older submissions under the
  [paired study rules](EXPANSION.md). Use the complete September patch,
  terminal only, and the complete older submissions. Reject an invalid
  or out-of-scope September patch at the issue level. Document empty or
  single-source pools.
* Use all target test descriptions as the public checks. Reserve the
  remaining previously passing tests for validation. Map every description
  to all matching methods of the changed upstream test modules. Report
  ambiguities, skipped tests and infrastructure problems. Require at
  least one locally reproduced September target success and failure,
  a negative base, a passing positive control and at least one additional
  reserved test. Pin SQLite, Python and dependency versions. Keep
  unsupported assignments and explain any environment repair.
* Freeze search code at `8e7eee9`, including
  [the transfer rule](EXPOSURE.md). Use adaptive, paired, consensus,
  additive, crossover with mutation, random and transfer. Limit each
  to eight new distinct proposals per task with no reduction and seed
  378. Stop at the first public pass. If a submitted state already passes
  the public test, use identical selection by every arm and skip needless
  profiling. Put September first, then earlier inputs in archive ID order.
  Retain every original including duplicates in eligibility accounting.
  Only transfer can use coverage and it pays for each instrumented run.
  Require agreement with the regular test outcomes for any profile used.
  Do not expose hidden results to a proposal or choose among answers using
  those results.
* Seal decisions before reviewing full-suite outcomes on the same task.
  Grade the unchanged base, every submitted tree, and all nominations.
  Reapply each accepted patch with Git and repeat in a fresh checkout.
  A recovery must pass both stages, differ from all inputs and have every
  input graded as failing on the full contract. Record build failures and
  unknowns separately. An unavailable outcome cannot prove a failure.
  Report all assignments, unsuccessful searches, proposals and tests,
  elapsed and child CPU time, generation calls, observed span and
  unpriced work. Comparison totals include failures and shared charges.
  No model inference is allowed during recovery.

The primary comparison is transfer versus adaptive on confirmed new
recoveries over all twelve assignments. Report selection and alternative
solutions separately. A zero is a valid result. This study cannot
establish general superiority on its own.

## Separate checks for failed positive controls

Two assignments failed calibration on the original Python 3.11.15
environment. Preserve those failures in the twelve-case comparison.
The following environment repairs were chosen after inspecting their
tracebacks. No test or submission changes are allowed. Run the same
frozen program separately only if the negative, partial and positive
controls work. Keep these results separate from the original comparison.

* On 11477, Django's test for settings in a child process rebuilds
  `PYTHONPATH` and invokes its own interpreter. The parent could import
  asgiref from the dependency directory but the child could not.
  Give a private Python 3.11.15 virtual environment access to that
  same pinned directory through its own site-packages. All 154 tests
  then passed for the reference. One still failed for the submission
  and two failed for the unchanged base.
* On 13212, URL parsing raised an exception for the fixture's invalid
  bracketed address on Python 3.11.15 before the test could check
  Django's message. The system's Python 3.9.6 accepted the same parser
  call. Its first calibration could not import ParamSpec. Repeat in a
  dedicated 3.9.6 virtual environment with the
  [typing_extensions 4.13.2 source](https://github.com/python/typing_extensions/blob/4.13.2/src/typing_extensions.py).
  The file SHA-256 is
  `a38f2a7004e54faa907112f33af6b34a33d71d4d2709bc392d28709748ebb5a8`.

The study driver still runs on the original modern Python. Set
`MOSAIC_BENCH_PYTHON` for the test processes only. Use the
[unchanged driver](https://github.com/nazeeh111/Mosaic/tree/9978222)
with `python3 -B -m bench.partial calibrate CASE --root DIRECTORY`.
Use a different directory from the primary study. Inspect the returned
controls. For eligible cases run the same command with `run` in place
of `calibrate` in that environment. The directory must be empty on an
interpreter or dependency change because the original calibration ID
does not include those details.

## Outcome across all twelve assignments

**Transfer 0/12, adaptive 1/12 on the registered tests.** The primary
hypothesis was that line coverage could improve the adaptive result.
It did not. The one new adaptive answer passed 205 mapped tests twice
but later changed database rows on 40 of 240 additional checks.
No new answer in this comparison survived that challenge. The archived
score and the subsequent rejection answer different questions. One
discordant pair cannot establish a reliable ranking.

Of the twelve assigned tasks, ten passed calibration. Of 300 earlier
archive entries considered on these ten, 112 were eligible. Together
with ten September submissions, they yielded 110 distinct versions.
Every input failed a full check on nine issues. One of the 14 versions
on 16263 had an unavailable grade, leaving that pool incomplete. No
test method was skipped on the ten calibrated cases.

| Case | Older eligible | Distinct input versions | Public / full methods | New answers on the mapped tests |
| --- | ---: | ---: | ---: | --- |
| 11400 | 20 | 19 | 6 / 64 | None |
| 11477 | — | — | — | Reference control failed |
| 11820 | 12 | 13 | 2 / 63 | None |
| 13195 | 19 | 18 | 5 / 413 | None |
| 13212 | — | — | — | Reference control failed |
| 13406 | 6 | 7 | 3 / 35 | None |
| 13512 | 6 | 3 | 3 / 35 | None |
| 14140 | 11 | 8 | 4 / 205 | Adaptive, proposal 1 |
| 15022 | 5 | 6 | 3 / 63 | None |
| 15563 | 8 | 9 | 2 / 31 | None |
| 15629 | 12 | 13 | 2 / 122 | None |
| 16263 | 13 | 14 | 3 / 103 | None, one input ungraded |

Some descriptions match multiple Django methods. The 387, 203, 59 and
117 full descriptions for 13195, 14140, 15022 and 15629 respectively
expanded to the counts shown. The public target descriptions were
one-to-one. The records preserve both sets of names.

| Strategy | Tasks with proposals | New programs | Ordinary probes | Unknown probes | Profiles | Full grades | Wall seconds | Child CPU seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Adaptive | 10 | 73 | 193 | 19 | 0 | 122 | 12,724.1 | 686.1 |
| Additive | 10 | 80 | 200 | 23 | 0 | 120 | 12,564.7 | 695.8 |
| Consensus | 4 | 17 | 137 | 2 | 0 | 120 | 10,338.0 | 577.0 |
| Crossover and mutation | 10 | 80 | 200 | 15 | 0 | 120 | 12,571.7 | 699.8 |
| Paired | 10 | 80 | 200 | 15 | 0 | 120 | 12,848.6 | 699.6 |
| Random | 10 | 80 | 200 | 27 | 0 | 120 | 12,019.3 | 676.5 |
| Transfer | 2 | 3 | 123 | 1 | 120 | 120 | 14,415.8 | 797.6 |

Wall seconds sum public runs, additional profiles, grading and planning.
CPU covers test children. Every method pays for all its requests,
including failed and common runs. These totals exclude downloads and
checkout preparation. Adding the 32 calibration calls outside those
totals adds 1,534.0 seconds and 76.6 CPU seconds to **each** strategy.
The 72 calibration calls in all took 3,405.1 seconds and 171.5 CPU
seconds. The other 40 are already counted in the table. Concurrent
host load limits comparisons of wall time.

The September attempts reported 711 model calls and a summed observed
span of 3,499.9 seconds. No arm made additional model calls. Missing
historical spending and duration prevent an all-in price or latency
comparison. Reported provider zeros are not reliable dollar prices.

### Supplementary results

[The environment checks](results/partial-rechecks.jsonl) retain the
unsuccessful 3.9 dependency attempt as well as both successful
recalibrations. Both replacement environments reproduced partial
successes, with 15 distinct inputs on 11477 and 14 on 13212. None of
the seven strategies produced a public pass on either. The extra
calibration runs cost 129.6, 301.0 and 290.5 seconds in file order.
Their test CPU times were 5.5, 11.2 and 13.2 seconds. These separate
trials leave the primary result unchanged.

The [assignment experiment](ANALOGY.md) revisits 13406 after seeing
the misses. It is the only case where the new assignment rule had a
usable evidence split. The [follow-up checks](CHALLENGES.md) include
the counterexample on 14140.

### Reproduce

For an offline check of all [primary records](results/partial.jsonl)
run `python3 -B bench/verify_transfer.py --partial` from the repository
root. This standard-library verifier rederives decisions, grades,
search budgets and charges from the stored observations. A hexadecimal
`passed` value encodes one Boolean per sorted method name in `public`
or `full`. The low bit corresponds to the first name. A null result
means no usable measurement. Packing checks an exact round trip.

For new measurements use the [pinned dependency setup](README.md#reproduce)
and `python3 -B -m bench.regression_states`. Use one absolute
`MOSAIC_BENCH_DATA` directory and the [frozen source](https://github.com/nazeeh111/Mosaic/tree/9978222).
Run `python3 -B -m bench.partial fetch` to obtain and check the inputs.
Review submitted patches in `partial/review`, the September patches
and the upstream test changes. Use a disposable, credential-free
environment. With Python 3.11.15 set for `MOSAIC_BENCH_PYTHON`, run

```sh
python3 -B -m bench.partial run
python3 -B -m bench.partial evidence
```

The original trial used two disjoint case lists on the same machine.
On the current source run
`python3 -B bench/verify_transfer.py --pack "$MOSAIC_BENCH_DATA/partial/study/summary.jsonl"`.
Inspect the resulting `summary.compact.jsonl` and compare counts rather
than expecting identical timings.
