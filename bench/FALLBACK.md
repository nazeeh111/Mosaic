# What if the shared mistake is the default?

Django [ticket 32855](https://code.djangoproject.com/ticket/32855)
reports labels that ignore the ID of a rendered choice. An earlier
[repair trial](EXPANSION.md) selected an input on Django 14534 and
the upstream suite rejected it. A disabled automatic ID exposed the
problem. Some submissions correctly recovered a supplied ID, then
manufactured an ID when there was none.

This is a development case. The historical failure informed the new
public check and the proposal rule. The issue, upstream changes and
earlier controls were already available.

## Proposal and challenger

For a function or method that originally returned one expression, look
for workers that kept that old expression as a fallback. Remove it
temporarily to reveal what each version would otherwise return.
Compare the resulting expressions by their Python syntax trees. The
[rule](fallback.py) recognizes two-way `or` expressions, returns under
a condition, a temporary variable returned after a check and calls with
a final fallback argument.

Require matches in two different forms of code, with an exact supplying
expression in at least one input. Match the owning class, function,
parameters and decorators. Restrict free names to parameters. Replace
the original return expression and reparse. A nomination still needs all
the behavioral checks. A fallback can be necessary for valid inputs.

The [single-worker challenger](fallback_trial.py) deletes `or` and
the original fallback in one submission and keeps all its other edits.
This measures whether the agreement step is needed for the resulting
bytes. The two rules are separate experimental proposers. Neither
participates in ordinary `mosaic recover`.

## Public comparison

Use the [pinned Django base](https://github.com/django/django/tree/910ecd1b8df7678f45c3d507dde6bcb1faafa243)
and the 30 [submission archives](sources.py) in the expanded panel.
One reported success, one unavailable or invalid submission, six outside
the declared files and one unapplied diff leave 21 submissions and
10 distinct edited programs. Count each distinct tree once.
The [screen](results/fallback-screen.json.gz) runs on all 22 historical
issues with 225 distinct input trees. Only this task triggered a
multiple-form nomination. It is not a general estimate of recovery rate.

Keep the six earlier checks and add a radio field with a prefix and
`auto_id=False`. Each of its two label IDs must be absent. Use all
eleven standard search methods, selection, an [alternative merge
base](rebase.py), single-worker deletion and agreement. Allow up to
12 new distinct trees per method, with seed 378. The first public
pass stops each search. Record every choice including syntax failures.
Retest each distinct selected answer or best witness in a fresh process.
Compute a method's charge from its planning time, every public trial
including the original pool, and its repeat. Identical measurements can
be shared. The sum of method charges would double-count shared work.
Elapsed times reflect this host and concurrent jobs. Original inference
prices and elapsed times are unknown. The recovery makes no model calls.

## What the old search could express

The [grid](results/fallback-grid.json.gz) enumerates the 3,072 admissible
combinations of the original 17 edits. Exactly 1,536 do not compile.
The rest have 192 distinct pairs of method syntax trees. Check the syntax
outside those methods is identical and test one representative per
pair on Django in a fresh Python process. The first run stopped after
172 representatives. Their stored identities and results were verified
before testing the final 20. The direct check also executed the extracted
label accessor for **each of the 1,536** parsable versions on the two
disabled-ID records captured from Django.

None passes the disabled case. The direct checks saw fabricated IDs on
768 versions, a type error on 384 and a missing key on 384. A single
observed edit already passes the other six checks. Exactly one missing
behavior is therefore necessary and sufficient to describe the gap in
this finite space. This does not bound other possible programs.

## Acceptance protocol

Record all public choices and the exact patch digest before grading the
nomination. Apply exported patches to fresh copies of the pinned source.
Check the base, each distinct input, the historical fix and every new
nomination. Require two fresh checks for a winner. Keep unexpected
failures and invalid setup distinct from rejection.

* Use the 26 selected upstream methods with the test changes from
  [Django PR 14534](https://github.com/django/django/pull/14534).
* Compare 360 labels to the IDs parsed from their rendered input
  elements. Vary the widget, prefix, ID template, explicitly supplied ID
  and grouping. The two preceding checks were calibrated on controls.
* Use the separately authored, blinded check with SHA-256
  `4590ce7fc11bbba43761defebeafe4ec3870ac29a282fef541432cf6453166f2`.
  Preserve that file unchanged. Open it only after sealing the public
  decisions. Report its controls, failures and scope separately.
* Record whether a different approach or the upstream control generates
  the same source bytes. A matching solution can demonstrate recovery
  from this pool without establishing a new algorithmic advantage.

## Reproduce

Use the native [environment](README.md#reproduce) and the
[execution boundaries](../SECURITY.md). The original analysis used a
Python 3.14 driver and Python 3.11 for Django. From a Mosaic checkout,
set `MOSAIC_BENCH_PYTHON` to the absolute path of Python 3.11. The
public archives use an ignored work directory. The first commands
prepare dependencies and inspect the source without running submissions.

```sh
python3 -B -m bench.deps
python3 -B -m bench.fallback_pool --fetch --export work/labels.patch
python3 -B -m bench.fallback_pool --screen
```

Review the code before execution. Run in a disposable, isolated
environment. Use a new destination for each run.

```sh
python3 -B -m bench.fallback_trial work/labels-trial
python3 -B -m bench.fallback_grid work/labels-grid
python3 -B -m bench.fallback_task work/labels-task
```

The last command creates a scoped Git project and ledger, imports the
submitted states, runs a zero-proposal search, audits the report and
reproduces the missing check. Its `next.json` describes the observed
pool. The separate grid supports the stronger finite-space conclusion.
Keep this local ledger private.

## Sealed public decisions

The [public record](results/fallback-public.json.gz) covers 96 different
programs, including 13 syntax failures, and two independent public
rechecks. Four distinct trees supplied the same lookup in three forms.
Two used `or`, one tested a variable and one supplied a default argument.
The agreement rule and single-worker deletion nominated the same patch
on the first trial. Their shared patch digest is
`f1a30a4549785e822ad5fb046cdc798f47fc2935e7e5dd6b0f8c71c04988b312`.
It differs from every admitted input and matches the historical positive
control on both editable files. **One worker supplied enough code.**
The other submissions supply additional evidence for choosing it.

| Policy | Extra trials | Syntax failures | Charged seconds | CPU seconds | Public checks |
| --- | ---: | ---: | ---: | ---: | --- |
| Agreement | 1 | 0 | 113.99 | 8.15 | Pass |
| Single-worker deletion | 1 | 0 | 112.87 | 8.09 | Pass |
| Select | 0 | 0 | 105.35 | 7.47 | Miss |
| Whole | 12 | 0 | 211.48 | 15.28 | Miss |
| Consensus | 1 | 0 | 116.69 | 8.26 | Miss |
| Smallest | 12 | 2 | 189.27 | 14.05 | Miss |
| Random | 12 | 7 | 151.26 | 10.77 | Miss |
| Greedy | 12 | 2 | 179.38 | 13.73 | Miss |
| Evolve | 12 | 1 | 205.20 | 14.62 | Miss |
| Rebase | 12 | 0 | 225.56 | 15.97 | Miss |
| Contrast | 12 | 3 | 176.49 | 12.98 | Miss |
| Additive | 12 | 0 | 219.91 | 15.62 | Miss |
| Paired | 12 | 2 | 174.50 | 13.68 | Miss |
| Frozen | 12 | 0 | 207.40 | 14.96 | Miss |
| Adaptive | 12 | 3 | 175.17 | 12.99 | Miss |

The public comparison took 825.94 seconds and 61.25 CPU seconds with
sharing. This includes common preparation of 47.93 seconds and 3.91 CPU
seconds, outside the per-method charges in the table. Separately, the
22-issue text screen took 232.22 seconds and 21.93 CPU seconds. Structural
classification, direct replay and the 192 measured representative
checks took 1,846.76 seconds and 133.68 CPU seconds combined. Time
lost to the interruption is unknown. No model calls took place in
these searches.

Run `python3 -B -m bench.fallback_verify` to check the stored decisions
and charges offline. Add `--replay` to reconstruct every search trial
and exported patch from the pinned sources without executing a submission.

## Independent grade

[The public decisions and blinded check digest](https://github.com/nazeeh111/Mosaic/commit/6c65ca397762f259ce053c40e0f05716bec5b987)
were published before opening the independent evaluator. The
[grader](fallback_grade.py) replayed every decision, applied the
exported patches with Git in new source trees and ran the three
suites in separate interpreters. The [blinded check](fixtures/fallback_independent.py.in)
compared both a handwritten label template and Django's own rendering
with expected IDs. Its nine cases include a widget that supplies a
different ID for every option.

| Program | Upstream methods passed | IDs matching rendered inputs | Blinded cases passed |
| --- | ---: | ---: | ---: |
| Unchanged Django | 24/26 | 30/360 | 1/9 |
| Nine earlier programs, each | 25/26 | 330/360 | 8/9 |
| Remaining earlier program | 17/26 | 30/360 | 1/9 |
| Historical fix | 26/26 | 360/360 | 9/9 |
| Exported patch, first application | 26/26 | 360/360 | 9/9 |
| Exported patch, second application | 26/26 | 360/360 | 9/9 |

Every earlier program failed all three suites. One raised 30 exceptions
on the HTML grid and a key error on the blinded case with IDs disabled.
A method with several failing subtests is counted once in the upstream
column. The [grade record](results/fallback-grade.json.gz) preserves all
subtest failures. This is one new recovery over a selected failed pool.
Its successful one-worker alternative was slightly cheaper.

Grading took 1,078.14 seconds and 92.16 CPU seconds, including replay
and controls. The combined 15-way comparison and grading took
1,904.08 seconds and 153.41 CPU seconds. The historical screen and
finite-space analysis above were separate experiments.

To repeat the acceptance checks, use a checkout containing the grader
and the exact public decisions. The first command compares the archived
record with the seal. The second executes the reviewed programs.

```sh
git show 6c65ca397762f259ce053c40e0f05716bec5b987:bench/results/fallback-public.json.gz | cmp - bench/results/fallback-public.json.gz
python3 -B -m bench.fallback_grade work/labels-grade
```

## Try the rule on a local failed run

The experimental [handoff command](fallback_recover.py) works with a
Mosaic ledger from a different Python project too. Use it from this
checkout. Point `STATE` at the local state directory and `CARD` at
its current `next.json`. For the example above, the state directory is
`work/labels-task/state` and the reported result directory contains
the card.

```sh
python3 -B -m bench.fallback_recover --state "$STATE" "$CARD" --out work/review.patch
```

That command audits the current handoff and writes at most one new
patch. It runs no project tests or workers. It considers only failed,
fully measured inputs and skips proposals already observed in the
current environment. A successful export is **unverified**. Inspect
the diff, ledger and local check commands. Use only trusted projects
or a separately isolated environment. To test the reviewed bytes, run

```sh
python3 -B -m bench.fallback_recover --state "$STATE" "$CARD" --verify work/review.patch
```

The second command checks the supplied bytes against a fresh derivation
before executing the ledger's checks. It replays the witness and tests
the proposed patch in temporary checkouts. A public pass needs two fresh
successes. A disagreement or checker failure stops verification. Results
are recorded in the ledger, so a confirmed pass supersedes the failed
handoff. No change is applied to the source repository. Use separate
acceptance checks before adopting the patch.

The Django replay also passed after exporting the 21 source snapshots
to a second ledger. The receiver reran the original checks, proposed
the same bytes and rejected an altered patch before running any tests.
The reviewed patch passed twice and the checkout stayed clean. This
extra workflow check took 602.92 seconds and 53.74 CPU seconds.
