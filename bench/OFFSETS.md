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
