# Recovering code from attempts that also edit tests

Three archived Django submissions changed `django/forms/formsets.py`
and also changed or added tests. The default command refused the mixed
patches. We selected only the implementation file and kept the five
committed public checks from the [earlier issue study](REBASE.md).
**All eight combinations of the resulting three edits failed.** Trying
a keyword from the attempts at another call succeeded on the first
new proposal. The result passed all 75 mapped Django methods twice.

This is a known development issue, Django 14608. The output was absent
from the three selected implementations and all eight combinations.
It matches an earlier solution, including the one reached with a
different [three-program pool](REBASE.md#recovery-from-live-worktrees).
Seven submissions excluded from that earlier study already had the file.
A simpler single-donor control also succeeds here.

## Why select individual files?

The [header screen](selected_replay.py) reads the same 30 public
[SWE-bench archives](https://github.com/SWE-bench/experiments) as
the prior study. There were 14,873 archive and task entries after
grouping duplicate IDs. Of 7,877 entries without a reported success,
7,631 had a unique nonempty prediction and 6,905 contained a simple
same-path Git header. With the default `tests` convention, 1,190 had
at least one path that would fail the scope check. In **1,141 entries
on 366 tasks** another header named a potentially usable Python file.

This screen uses unquoted, space-free header names. It does not apply
these patches, distinguish production files from all possible tests,
or establish that the programs ran. Non-success can include setup errors.
The counts describe an intake problem. We picked the familiar Django
issue and inspected the source changes before the live experiment.

## A missing call site

Two attempts added the same named argument when constructing an empty
error list. Their remaining changes differed. One initialized the list
early. The other preserved the deferred computation. Each passed a
check the other failed and their combined successes covered all five.
None supplied the argument at a second call that builds a list from
a validation exception.

The opt-in rule requires two distinct versions sharing an insertion,
a literal value, and a second untouched call to the same callee writing
the same target within the same function. The proposal keeps the shared
insertion and repeats it at the second call. The program must pass real
checks. The report records both supporting versions but a single donor
covers the input bytes. The [control](selected_replay.py) identifies
the sole one-keyword insertion and copies it to the other same-named
call. It reaches identical source without using test outcomes or checking
the destination variable. Neither procedure establishes a general rule
that duplicating keyword arguments is safe.

| Source on the pinned base | Public checks | Upstream methods |
| --- | ---: | ---: |
| Base | 1 / 5 | 71 / 75 |
| SWE-agent Claude 3 Opus | 4 / 5 | 69 / 75 |
| SWE-agent GPT-4o | 1 / 5 | 71 / 75 |
| Tools Claude 3.5 Haiku | 3 / 5 | 71 / 75 |
| Propagated keyword | 5 / 5 twice | 75 / 75 twice |

The [measurement file](results/selected.json.gz) binds each selected
version to its full patch digest. The unselected files were never used
for grading. All results here concern the selected files on this base.

## Cost and checks

Plain recovery needed 11 test processes, including discovery and two
repeats of a failed witness. It took 556.78 wall seconds. A separate
run from scratch with `--propagate --budget 1` took 329.84 seconds
and eight processes, including discovery and two confirmations. The
six additional grade runs with fresh checkout and setup took 970.65
seconds elapsed and 50.64 CPU seconds in total. These are single runs
on a heavily shared host. The success and failure do different amounts
of work. Historical inference bills and generation latency are unknown.
Recovery and grading used zero model calls.

During development a retry with the previous propagation rules exhausted
the same eight programs. It reused seven measurements and ran three
checks in 132.36 seconds of recovery time. After adding the new rule
a separate one-proposal retry used three cached measurements and four
fresh checks in 131.51 seconds. These are additional development runs
outside the from-scratch comparison.

## Reproduce

First check the stored choices and upstream verdicts with
`python3 -B -m bench.selected_replay`. To recompute header counts
from the [pinned archives](sources.json) and [expansion](expansion.json),
add `--screen`. Use [the earlier setup](REBASE.md#reproduce) and a clean
CPython 3.11.15 environment for live execution. Inspect the three
predictions named in `ARCHIVES` and the runners before running them.
Provide your own isolation and keep credentials out of the environment.

```sh
python3 -B -m bench.selected_replay --replay work/selected-trial
```

Use a new directory. The driver builds a disposable Git repository,
runs the plain and one-proposal searches in separate ledgers and
replays the six independent grades. Its timings and hashes can vary.
