# When no provider has the right answer

In 58 of the 63 complete [MBPP+ failure pools](SWITCH.md#frozen-public-result-on-mbpp),
some public call defeated **every** provider. Even an oracle restricted
to returning one of those outputs would fail the task. In 14 pools
there was exactly one such input. A simple fallback expanded full
coverage from 5 to 17 tasks. Coverage does not establish that a rule
can choose a correct provider. Recount with
`python3 -B -m bench.verify_mbpp --before-grade`.

## A testable response

Change one boundary in a failed program. A condition such as
`n < scale(k)` admits different repairs. One can include equality,
adjust the threshold, or change the argument `k`. The last change can
have a large effect even when it moves only one step. **Retain the
failed attempts.** A change that fixes a previously uncovered input
may break several others. Try a conditional choice over these programs
if none works by itself.

The ingredients have precedents. [Nopol](https://arxiv.org/abs/1811.04211)
studied conditional repair. [Test equivalence](https://arxiv.org/abs/1707.03139)
and [ExpressAPR](https://arxiv.org/abs/2305.03955) address redundant
validation. [SWE-Xplorer](https://arxiv.org/abs/2612.44936) pools
information from paths reaching the same code state during agent search.
Here the empirical question is whether a *rejected* modification can
be useful on only one side of a new branch, within a fixed proposal
budget and without asking a model. We make no claim of priority for
offset edits, search, or combining functions.

## Frozen protocol

The public roster, prior decisions and task names were available during
design. The earlier MBPP+ grade was running when the method was specified.
Do not use the grade to make decisions. Freeze this protocol and the
[source generator](../mosaic/offsets.py) before the new measurements.
Publish all public nominations before their independent executions.
The two studies reuse the same reserve. Treat the second as exploratory.

Use the same 63 complete pools, one comparison per task. Rank known
failures by decreasing public passes, then shorter source in characters,
then program identity. Alternate the first two, continuing if one
stream ends. These choices also mirror the [local control](collective.py).
Evaluate at most eight distinct new programs for each order. Skip
the original pool and stub. Stop at the first full public pass.

* **Bounds** favors expression contexts absent from the base, then
  changes to comparison strictness, indices, slice or range stops,
  arguments in computed thresholds, comparison operands, starts and
  return expressions. Use source order within a group and +1 before −1.
  An expression already present elsewhere in the base may be demoted.
* **Lexical** enumerates the same edits in file and byte order, with
  the same direction preference. Both orders are fixed before measuring
  a task. Only parseable programs reach execution.

Report direct successes for both orders. After a miss, additionally
try the [single-condition rule](SWITCH.md) on the original failures
and all failed trials from that order. Charge the extra public
validation. Neither method receives passing originals or fallback
programs. Reuse just the public measurements of original failures.
Execute both orders separately, including duplicates between them.
Grade the distinct public nominations twice in fresh isolated guests
with the independent judge. Include every miss, any inconsistency,
all test and setup costs, and the count of successful programs already
present elsewhere among the admitted submissions.

The primary comparison is bounds with the conditional second stage
against lexical with the same second stage. Also report the difference
from the direct rule alone, the previous adaptive search followed by
a single condition, local transformations, and the worker-plus-fallback
rule. Their budgets differ. No additional model calls are allowed.

## Prior development case

The [Django decimal example](regression.py) motivated the experiment.
Its signed-zero counterexample and best witness were inspected. Apply
each order independently to that one witness alone, stopping on the
first pass or after eight trials. Use fresh measurements of the seven
public checks. Confirm a success twice through its patch, and run the
pinned upstream tests twice. Compare against the reference using the
prior 3,744 calls, then separately around boundaries.

The second grid uses both signs, decimal places 0 through 16, exponents
from four below to one above the negative of the place count, and
coefficients 0, 1, 2, 5, 9, 10, 11, 49, 50, 51, 90, 99, 100, 101, 999,
1001 and 9999. Exercise both separator orders with and without grouping.
Also check values immediately below, at and above the powers of ten
at those positions with 36 significant digits. Construct these values
from exact decimal strings. Record every disagreement count even if
the public and upstream tests pass. A correction motivated by this
comparison needs a new evaluation. A single known issue cannot establish
transfer or an advantage over an expert.

### Public Django result

Using the ten archived submissions and the previously selected edit
mask, the [driver](offset_decimal.py) reconstructs the exact earlier
witness. Its digest starts with `3517e581`. The [new public record](results/offset-decimal-public.json)
includes the baseline, the witness that failed just the signed-zero
check, ten proposals across both orders and four confirmations. The
same change, increasing the precision argument in the threshold by
one, passed for both. Bounds reached it on trial 2 in 20.10 seconds.
Lexical reached it on trial 8 in 50.67 seconds. These times include
two confirmations per order. Total including preparation and controls
was 117.43 seconds elapsed and 12.37 seconds CPU for the command.

**Reject this repair.** [Both upstream runs](results/offset-decimal-grade.json)
passed six checks. Yet the number of discrepancies on the original
3,744 calls doubled to 32. On the [boundary grid](offset_grid.py) there
were 1,024 discrepancies in 13,872 ordinary calls and 192 in 2,448
high-precision calls. The grading command took 152.83 seconds elapsed
and 19.96 CPU seconds. It tested the single distinct patch selected
by both orders. For example, for `-0.0001` at three decimal places,
the patch returned `-0.000` where the reference returned `0.000`.
These are comparisons to one historical implementation. They may
include behavior outside a maintainer's intended contract.

### Frozen public transfer decisions

The [two orders](results/offset-public.json.gz) made 765 queries
on 517 distinct task and program pairs. Bounds made 373 trials and
nominated three direct answers plus three branches. Lexical made
386 trials and nominated four direct answers plus three branches.
Nine distinct task and answer pairs reached the grading queue.
The command took 734.05 elapsed seconds and 51.46 CPU seconds.
It reused original public measurements from the earlier study.
[Offline reconstruction](verify_offsets.py) from the archived sources
reproduced the full query order before grading.

### Transfer result

The [separate judge](results/offset-grade.json.gz) gave the same answer
on both runs for all nine nominees. The primary comparison favored
**file order by one**. All four tasks solved in bounds order were
also solved in file order. One additional task, 145, was solved only
in file order in that comparison.

| Rule on 63 pools | Accepted | Rejected | No public fit | All misses |
| --- | ---: | ---: | ---: | ---: |
| Bounds, direct only | 3 | 0 | 60 | 60 |
| Bounds with branch | 4 | 2 | 57 | 59 |
| File order, direct only | 4 | 0 | 59 | 59 |
| File order with branch | 5 | 2 | 56 | 58 |
| Prior adaptive with branch | 3 | 2 | 58 | 60 |
| Prior local transformations | 1 | 1 | 61 | 62 |
| Prior simple fallback with worker | 5 | 2 | 56 | 58 |

The only accepted branch in either new order was on task 741 and used
two existing workers. **No failed offset change contributed to an
accepted branch.** The direct changes did find new fits. Tasks 162, 170
and 453 passed with both orders and eluded all three preceding controls
listed in the table. The generated sources differed from the originals,
but a previously admitted submission outside each failure pool had
already solved the task. There was no additional task-level coverage
over that larger collection. We have no evidence to prioritize these
bounds over a scan in file order.

The grading command used 263.27 elapsed seconds and 22.63 CPU seconds.
Overall the two commands used 997.32 elapsed seconds and 74.09 CPU
seconds, including compilation in each stage. They added 765 public
queries and 18 independent grading runs, with no interruptions.
The earlier submissions, prior public tests, download, static
reconstruction checks and development time are outside this total.
The historical agent cost is unknown. Neither command used a model.

### Reproduction

Use `python3 -B -m bench.verify_offsets` to count the recorded outcomes
offline. Add `--rebuild work/mbpp-inputs` on Python 3.14 to regenerate
all proposed programs and replay both orders from the archives. The
offline verifier checks all charges and rederives branch decisions using
sets of indices. The source rebuild also checks every individual edit.

To execute the experiment again, first follow the
[MBPP+ setup](SWITCH.md#repeat-the-mbpp-study) for the runtime and data.
Run the following from `a319e27` or the same pinned source files. Fresh
measurements will have new digests. The sample commands keep each stage
in the same new directory. Keep an unmodified copy of the public file
before invoking the last two commands.

```sh
out=work/offset-replication
python3 -B -m bench.offset_study work/mbpp-inputs "$out"
python3 -B -m bench.verify_offsets --before-grade --public "$out/offset-public.json.gz"
python3 -B -m bench.offset_study work/mbpp-inputs "$out" --public "$out/offset-public.json.gz"
python3 -B -m bench.verify_offsets --public "$out/offset-public.json.gz" \
  --grade "$out/offset-grade.json.gz"
```

For the Django development case, review the [native execution
precautions](README.md) and the pinned witness before running in an
isolated environment. Only the reviewed witness and the local changes
to it run as candidate code. The archive loader verifies all ten
submissions before reconstruction. The published mask refers to the
earlier recovery on the same ordered submissions.

```sh
export MOSAIC_BENCH_PYTHON="$(command -v python3.11)"
python3 -B -m bench.deps
python3 -B -m bench.sources 11206
python3 -B -m bench.offset_decimal work/decimal-public.json
python3 -B -m bench.offset_decimal work/decimal-grade.json --public work/decimal-public.json
```

## Combining two rejected repairs

A failed public-to-private transfer can itself supply a program. Give
Mosaic both the original decimal repair and the failed precision
adjustment. Keep the earlier seven checks and promote only the observed
counterexample at `-0.0001` and three places. Both inputs are
algorithmically generated versions descended from the same archived
search. They are **not two new independent agent runs**.

The [new composer](../mosaic/local_choice.py) looks for a shared test
elsewhere in both functions and a single expression at which they
differ. It can use the test to choose between the two expressions.
Specializing the new conditional either way must reconstruct the
corresponding function syntax. This was developed after inspecting the
two failures and the function. The experiment is a diagnostic.

The [public run](results/choice-decimal-public.json) used fresh
measurements in two separate ledgers. Each search had eight proposals
available. The original edit search exhausted its available programs
after three proposals. Version 2 of the composer supplied no additional
programs. With version 3, the second proposal used `not decimal_pos`
from line 25 to choose a precision argument on line 30. Each input
failed one of the eight checks, on different cases. The new program
passed all eight twice after reapplying the patch.

| Search on the same two inputs | Trials | Test processes | Seconds elapsed | CPU seconds |
| --- | ---: | ---: | ---: | ---: |
| Ordinary | 3 | 16 | 82.87 | 8.36 |
| Compose | 2 | 14 | 75.18 | 7.67 |

These are single local timings. Preparation and both searches together
took 191.02 seconds and 19.68 CPU seconds. There were no model calls.
The two input versions were already available from previous experiments.

### Grade fixed before execution

Rerun the six upstream checks twice and recount all earlier comparisons.
They are now regressions. For a separate gate, use [a fixed sampler](choice_probe.py)
with seed 20270101, 8,192 distinct argument lists, and grouping settings
2, 4 or (3, 2, 0). Previous grids used grouping 3. The sampler varies
sign, scale, coefficient width, separator, grouping and precision,
including unspecified precision. For comparison, the SHA-256 of the
canonical list of Python string representations of sampled tuples was
`cc2a6c617229105d262ac172d2431805f2b0a6b1b2430dc6f0d5826c3b967ac6`.
Run `certify` on the new program and both earlier repairs. Require the
gate to reject the base and inputs and to accept the candidate twice.
Check the discrepancy counts separately. Record failures as well as
passes. Different calls can exercise the same effective behavior.

Reproduce using the Django setup above from the project root.

```sh
python3 -B -m bench.choice_decimal work/decimal-replay
python3 -B -m bench.choice_decimal work/decimal-replay --public work/decimal-replay/public.json
```

### Independent gate results

[The separate gate](results/choice-decimal-grade.json) rejected the base
and both prior programs. It accepted the combined patch twice. The
upstream module ran six checks twice with no failures or skips. The
patch matched Django's reference on all 8,192 fresh arguments, all
3,744 earlier calls and all 16,320 boundary calls. Grading took 190.11
elapsed seconds and 21.88 CPU seconds including a separate recount.
The [nomination and gate code](https://github.com/nazeeh111/Mosaic/commit/ef3509ea662d3eb0afc30c3f63694004d31fcf19)
were published before the gate ran. The verifier and judge were run
by this project. No outside lab was involved.

After grading we inspected [the upstream change](https://github.com/django/django/pull/11206).
For ordinary integer precision `p` from 0 to 31 the reason for the
agreement is simple. Django right-justifies the single digit 1 to
width `p` with leading zeros after the decimal point. Its threshold
is one tenth when `p` is zero, and ten to the power `-p` otherwise.
Mosaic chose the same exponent using `p + 1 if not p else p`.
Both compare the absolute magnitude with the threshold. Below it,
Django formats zero. The candidate starts with a zero integer part
and `p` fractional zeros, giving the same parts before grouping. Above
it, including equality, the original formatter runs. Unspecified
precision bypasses both thresholds.

**Limit.** An additional check after inspecting the reference found
that for `Decimal('-0.01')` with `'.'` as separator, precision `True`,
`-1` or `-2` causes the combined patch to raise `InvalidOperation`.
The reference returns `'0.0'` for `True` and `'0'` at both negative
precisions. These inputs were outside the declared evaluation.
The diagnostic took 65.17 elapsed seconds and 6.76 CPU seconds
including two fresh checkouts. The candidate is not a drop-in
replacement across all values the upstream implementation accepts.

**Applicability.** Replaying the 63 earlier pools statically generated
zero such expression choices, even after adding all failed offset
trials. That measures the narrow opportunity for this rule. The
Django recovery says nothing about its average success rate.

Recount the controls and sealed results with
`python3 -B -m bench.verify_choice`. To check applicability from the
pinned archives, add `--exposure work/mbpp-inputs` with Python 3.14.
The exposure count refers to composition version 3.

## A wider precision contract

**Post hoc development.** After reading Django's reference and the
out-of-range results we promoted the three failures above into one more
public check. We used the same two starting programs. Version 4 can
replace a parameter by a minimum or maximum with an operand of the
other program's addition or subtraction. This is a new hypothesis.
It can produce a value that neither parent returned at that input.

In the [public run](results/limit-decimal-public.json) both inputs
failed the additional check. Ordinary search again missed after
exhausting three proposals. It used 24 test processes, 135.31 seconds
elapsed and 12.78 CPU seconds. Composition tried a minimum, then a
maximum. The second proposal used `max(1, decimal_pos)` and passed
the nine checks twice. Composition used 21 test processes, 119.50
elapsed seconds and 10.65 CPU seconds. Including preparation, the
command used 290.64 elapsed seconds and 26.92 CPU seconds.

**Pre-grade decision.** Use the [fixed comparison grid](limit_probe.py)
of 12,096 typed calls. Include both signs, zero, very small and very
large magnitudes, ordinary and high precision, Boolean and negative
places, and new grouping and separator combinations. No value in
the grid equals the newly promoted `-0.01`. Require fresh rejection
of the base and both inputs and two confirmations of the selected
program. Repeat the earlier 28,256 calls and the upstream test module.
The generator has been influenced by knowledge of the reference and
the types already known to fail. Keep this result separate from the
earlier prospective gate.

```sh
python3 -B -m bench.choice_decimal work/wider --limits
python3 -B -m bench.choice_decimal work/wider --public work/wider/public.json
```

On the earlier MBPP+ transfer tasks, the limit rule proposed no changes
from the 63 original failed pools. Adding the unique failed trials from
both boundary orders gave opportunities in eight tasks. Before testing
them we chose to query every distinct limit proposal on the public
checks, retain the first public fit in generated order for each task,
and grade those nominees twice in separate WASI guests. Report all
63 outcomes and the incremental cost in addition to the earlier public
measurements. Neither public eligibility nor a top public score
establishes transfer.

### Wider result and transfer limits

[The wider gate](results/limit-decimal-grade.json) rejected the base
and both earlier inputs, then accepted both confirmations. All 12,096
additional calls agreed with the reference. All 28,256 previous calls
still agreed, and the six upstream tests passed twice. The grading
command took 156.42 seconds elapsed and 19.08 CPU seconds. Preparation,
both searches and grading together took 447.06 elapsed seconds and
46.00 CPU seconds. This excludes all preceding work, training and agent
generation. No generation prices were available. No model was called
during recovery.

Why the change helps is visible in the expression. At widths below
one, right-justifying the digit 1 still yields 1. So the threshold
exponent should use at least one position. In Python, when `True`
compares equal to 1, `max(1, True)` returns the first operand, the
integer 1. This avoids formatting `True` inside a decimal exponent.
Neither the comparisons nor this explanation establish agreement for
arbitrary objects or precisions beyond feasible resources.

**No transfer success from this rule.** The [eight eligible pools](results/limit-screen.json)
produced 22 distinct task and program pairs. Every proposal failed
a public check. No nominee existed for a second stage. All 63 pools
therefore missed. The [isolated screen](limit_screen.py) took 233.93
elapsed seconds and 19.38 CPU seconds in addition to the earlier
measurements and static inspection.

We also [checked applicability](composition_scope.py) on the 22 issues
in the full historical, transfer and expansion manifests. Within the
allowed source paths, 279 applied submissions gave 225 distinct task
and program pairs. This inspection included all applicable submissions
regardless of upstream status, without running them. Version 4 generated
eight expression choices on Django 11206 and none elsewhere. No original
pool generated a local limit. The [scope record](results/composition-scope.json)
includes the empty pool. Its initial static pass used 356.59 elapsed
seconds and 32.09 CPU seconds. The result motivates testing the use of
an earlier failed transformation as the second input. Do not read
these counts as a recovery rate.

```sh
python3 -B -m bench.verify_choice --limits
python3 -B -m bench.limit_screen . bench/results/limit-screen.json --verify
python3 -B -m bench.composition_scope
```

To regenerate the last two screens, use the pinned MBPP+ data and
runtime above and run
`python3 -B -m bench.limit_screen work/mbpp-inputs work/new-screen.json`.
For the native [source setup](README.md), run
`python3 -B -m bench.composition_scope --fetch --rebuild` to include
all 22 archives. Omit `--fetch` when the cache is populated.

## Replaying from one witness

Would the wider result require a person to supply the second program?
In a retrospective replay we removed that program. The search received
only the earlier witness starting with `3517e581` and the same nine
checks. Neither the file for the second input nor its test outcomes
were loaded into the search. The [method](../mosaic/composition.py)
had already been developed on this task.

[Ordinary search](results/single-decimal-public.json) exhausted its
two proposals in 87.09 elapsed seconds using 18 test processes. With
`--compose` the sixth trial increased the precision in the threshold
and reproduced the previous rejected repair. It fixed the signed-zero
check at zero places but lost the other signed-zero check. One check
still failed on both programs. The planner prioritized two bounds
over choosing between the original expressions. A minimum missed.
The maximum on trial eight produced the same passing bytes as the
two-input search. Recovery alone used 36 test processes, 173.68
elapsed seconds and 17.96 CPU seconds, with no model calls.

The [gate](results/single-decimal-grade.json) saw one input and one
contributor. It rejected the base and the input. The candidate passed
twice, passed the six upstream checks twice and matched all 40,352
previous comparisons. These are repeated checks on the same task.
The commands for preparing the two searches and grading used 542.15
elapsed seconds and 52.75 CPU seconds in total. Building the original
witness and generating the archived submissions are outside this total.

```sh
python3 -B -m bench.verify_choice --single
# Optional native replay with the dependencies and approved source cache above.
python3 -B -m bench.choice_decimal work/one-replay --single
python3 -B -m bench.choice_decimal work/one-replay --public work/one-replay/public.json
```

## Single-failure transfer protocol

The original [120-task public panel](SWITCH.md#transfer-protocol-on-mbpp)
contains 17 tasks with exactly one distinct failed submission after
removing the empty stub. Forty tasks have none and 63 have at least
two. Use **all 17**. They were excluded from the earlier multi-input
comparisons. The original submissions have already been graded.
This tests new proposals using the same reserve. It is not a fresh
blind benchmark or a test of whether every original agent failed.
The [driver](one_failure.py) receives the public verdicts of the
stub and the sole failed implementation, never a passing submission
as a donor. No code from an archive runs outside the pinned guest.

* The primary comparison is the single-input composer against direct
  shifts in source order, restricted to changed expression contexts.
* Run ordinary recovery and the earlier strictness and argument
  normalization control too. Cap each method at 16 public program
  queries. Count usage even when methods ask the same question.
* Give the simple fallback control the earlier constants and argument
  projections. Use the first complete fit if there is one. Otherwise
  try the earlier worker-plus-fallback branch with up to two conditions.
* Record public passes and failures, counts and timing. Publish the
  nominations before the independent judge reruns each distinct
  proposed program twice. Count programs that reproduce another
  admitted submission separately. Report misses even if nothing fits.

This is a comparison of the underlying search policies, using the
guest's batch verdicts. It excludes CLI discovery and provenance
replay. No recovery model calls are allowed.

### Single-failure results

The [public decisions](results/one-public.json) contain 540 program
queries on 452 distinct task and program pairs. Only one program passed
the visible checks. [Frozen before grading](https://github.com/nazeeh111/Mosaic/commit/a1b1c4909c3f882bd6cf2b769616d84641086364),
it passed both independent runs on task 9, including 51 reserved
examples. It differed from the other admitted submissions. A different
submission had already solved that task. The 17 tasks have 1,400
reserved inputs in total. Only the nominated task reached the judge.

| Search | Public queries | Accepted | No public fit | Rejected after nomination |
| --- | ---: | ---: | ---: | ---: |
| Ordinary recovery | 20 | 0 | 17 | 0 |
| Single-input composer | 91 | 0 | 17 | 0 |
| Direct changes in source order | 90 | 1 | 16 | 0 |
| Local transformations | 145 | 0 | 17 | 0 |
| Simple fallback | 194 | 0 | 17 | 0 |

The composer failed on all 17 and the simpler control won by one.
This sample offers no evidence that generating a second version
improves average performance. The option remains explicit. The
[grade](results/one-grade.json) is a second use of the earlier
reserve on these tasks. The same restrictions as the
[transfer study](SWITCH.md#transfer-protocol-on-mbpp) apply.

The public command used 315.00 seconds elapsed and 23.42 CPU
seconds. The grade took 164.86 and 13.89 seconds respectively.
Together these commands took 479.86 elapsed and 37.31 CPU seconds
including the guest setup. Prior observations of the stub and failed
programs were reused. The original generation cost is unknown.

To rerun with the MBPP+ setup above, use revision `647c093` for
the frozen solver. For an offline recount use `python3 -B -m
unittest discover -s tests -p test_offset_evidence.py` on the
current checkout.

```sh
python3 -B -m bench.one_failure work/mbpp-inputs work/one-public.json
python3 -B -m bench.one_failure work/mbpp-inputs work/one-grade.json --public work/one-public.json
```
