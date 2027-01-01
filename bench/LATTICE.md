# What can several wrong programs agree to do?

Suppose two implementations give integer results. Both are at least
as high as the requested answer. If one of
them is exact on each example, their minimum solves those examples.
This experiment asks what changes when the workers disagree in both
directions and an arbitrary formula of minima and maxima is allowed.
For Boolean outputs these operations are AND and OR.

## Scope and prior work

This is a retrospective study of the [archived EvalPlus comparison](COLLECTIVE.md).
We know the previous results and have inspected how often two workers
cover all the public examples, including the fit of a few branching
rules. The old split is useful for comparability. Neither cohort is new
data. No response to a newly combined program on the extra examples
has been used to choose its formula.

[Combining partial programs](https://arxiv.org/abs/1505.05868),
[lattice interpolation](https://arxiv.org/abs/1110.0321) and
[aggregation by minima and maxima](https://arxiv.org/abs/0808.2619)
all have a history. The question here is whether a small record of
comparisons, available from a failed worker, can supply a useful
executable program, a pair of disagreeing solutions, or a short
certificate of what another worker must contribute. No claim of
priority for the underlying mathematics is intended.

## Fixed comparison before grading

1. Keep all 68 functions, the original normalized sources, the original
   examples, the roster and all eligible failed groups from the earlier
   study. Report the four fixed teams, the subset of publicly unsuccessful
   programs and all distinct pairs separately. The same function and
   some of the same programs occur many times. Avoid treating groups
   as independent problems.
2. Inside a [WASI guest](lattice_guest.py), compare each output to the
   reference on each public example. Check every original verdict against
   the earlier data. For each worker record two bits per output position,
   indicating at least the target and strictly greater than the target.
   Require a common outer type across examples and the exact reference
   type at each position. Use ordered finite floats, integers, Booleans
   and strings, or one layer of lists or tuples of these. The length must
   match on each call. Discard a column on an exception, unsupported
   output or incompatible shape. Count the entire group on abstention.
3. Use one formula for every call and coordinate. A worker is an input
   to that formula. Permit arbitrarily nested `min` and `max`, with no
   constants, learned thresholds, negations or example lookup. Require
   at least two usable failed workers. Return a smallest conflict by
   number of examples when no such formula fits. This concerns the
   retained columns and the chosen class only. It cannot rule out a
   repair in general.
4. Construct the exact lower and upper bounding programs. Use the bound
   with fewer distinct contributors as the primary nomination, breaking
   ties by total references to workers, then number of clauses, then
   lower first. Compare it to **one minimum or maximum of two workers**
   in pool order, minimum first, and the previous guard composition and
   adaptive edit searches. The first simple pair that fits is the pair
   control. Keep both endpoints even if one is larger. Also report whether
   they agree on additional examples and how often agreement is wrong.
   No authority is assigned to agreement itself.
5. Generate Python functions calling the selected bodies with fresh
   copies of list inputs. Execute the actual code on public inputs.
   Record the decisions and freeze that file before the separate grade.
   In new isolated sessions evaluate the original and additional
   examples twice. Require a correct result on every call for credit.
   Keep every rejected public success and every unresolved group in
   the totals. Report distinct tasks, timings and how much work was
   shared. These samples have no original price or latency records.
   No model runs during this experiment.

## Why a two-example witness suffices

On one position `i` call the workers that are at least as high as the
target `A[i]`. Let `B[i]` contain the workers that are at most as high.
Ties belong to both. A necessary and sufficient condition is that
**every A intersects every B**, even across two different examples.

For necessity, replacing each input by whether it meets a threshold
turns any fixed min/max formula into the same monotone Boolean formula.
It must be true on `A[i]` and false on the complement of `B[j]`, where
the latter uses a strict comparison. If the sets are disjoint, the
former is a subset of the latter. No monotone formula can do this.

For sufficiency, take the maximum, over all `A` sets, of the minimum
worker output in each set. On position `i`, its own term reaches the
target. Every term includes a worker in `B[i]` and so cannot exceed it.
The dual construction takes a minimum of maxima over the `B` sets.
Both fit. Repeated sets and supersets can be deleted by absorption.

On any new ordered outputs the first construction is a lower bound
for every fit. Once all workers in one `A` set meet a threshold, the
Boolean formula has to accept. The dual argument gives the upper
bound. Both are attainable. If the endpoints differ, at least two
fitting programs predict different results on this input. If they
agree, all fits agree. There is no guarantee that the desired program
is among them. This statement assumes all worker outputs exist and
the order and types are well defined.

A conflict involving one position comes first. Then test pairs of
positions from the same example before pairs from different examples.
This yields a minimum number of examples, at most two. A new worker
must reach the target on the first position and stay below or at the
target on the second. Satisfying one conflict need not settle the rest.

The [small-system test](../tests/test_lattice.py) generates the closure
of worker projections under both operations, independently of this
construction. It checks every two-example system on three workers with
values in `{0,1,2}`. Across 3,402 systems it checks impossibility
witnesses, both extrema and the predicted range on all 27 inputs.

## What exactly would one more worker have to do?

Keep every pair `(i,j)` where `A[i]` misses `B[j]`. Adding a single
complete worker removes that conflict precisely if the worker reaches
at least the target at `i` **and** at most the target at `j`. Require
both inequalities for every conflict. Collapse the repeated positions.
Positions on both sides require equality. The rest have one-sided
requirements or no requirement beyond producing a comparable result.

These conditions are necessary and sufficient. Old intersections
cannot disappear. Each missing intersection can only be supplied by
the new worker. The new column can do this while getting every answer
wrong. For example, consider the two observations

| Example | First worker | Second worker | Required | New worker |
| --- | ---: | ---: | ---: | ---: |
| A | 4 | 2 | 2 | 1 |
| B | 3 | 1 | 3 | 4 |

Any min/max expression of the first two workers is nondecreasing
in each argument. Both inputs decrease from A to B but the desired
answer increases. The task for the third worker is to return at most
2 on A and at least 3 on B. Its actual answers, 1 and 4, satisfy
both constraints. Taking the median of the three workers gives the
desired answer both times.

```python
from mosaic.lattice import Bounds, Conflict, fit

history = [([4, 2], 2), ([3, 1], 3)]
miss = fit(history)
assert isinstance(miss, Conflict)
assert miss.contribution.requirements() == {0: "<=", 1: ">="}
new = [1, 4]
assert not miss.contribution.misses(new, [2, 3])
repaired = fit([([*xs, v], y) for (xs, y), v in zip(history, new, strict=True)])
assert isinstance(repaired, Bounds)
assert repaired.predict([4, 2, 1]) == (2, 2)
assert repaired.predict([3, 1, 4]) == (3, 3)
```

The test also withholds every possible third column on a two-observation
grid with values in `{0,1,2}`. It compares the task's verdict with an
independent enumeration of all expressions on three workers.

## Further test using failed searches

The public inputs exposed very few direct fits. This led to a second
experiment before grading either set of new programs. Use all unsuccessful
trials that were previously generated within a group by any of the eleven
archived searches. Admit a group only if no original or trial in the
group passed the public suite and every public example had a passing
program somewhere in that group. Exclude the empty base as a contributor.
This is a resource-saving filter. It can omit solvable vector problems
where different workers cover different positions of the same output.

The screen gives **215 groups** on the first panel and **740 groups**
on the second. Reconstruct all 5,522 distinct task and program pairs
in those groups using the original planner and outcome records.
Check their identities and run them on the public examples in WASI.
Require a supported single function before combining any source.
Apply the same rule, control and grade as above. No behavior observed
in another group can supply an extra program. Report the work of all
earlier strategies separately. They had already been run.

For the one-worker contract, withhold each complete contributor once
within each supported failed group. Count an opportunity only if the
other columns admit no fit. Check the requirements against the held
out worker. Recompute feasibility on the complete set. Also test
requiring exact answers on every constrained position and fixing
just the first conflicting pair. This study tests a public solvability
statement, separate from the independent grade.

## Results

The original programs alone rarely fit this rule. Of 1,078 normalized
programs across 68 tasks, 733 supplied usable comparisons. Only **20 of
5,436** eligible groups admitted a fit. The chosen bound passed all the
additional examples twice in 13 groups. The pair control passed the same
13. Other methods in the [older comparison](COLLECTIVE.md) had already
solved every one of them. In 76 additional calls across overlapping
groups the endpoints agreed on a **wrong** answer. Do not accept an
output on agreement alone.

A more interesting test used **only groups where all eleven searches
missed**. Of the 5,522 distinct task and program pairs replayed in the
955 screened groups, 3,218 were usable. Thirty-three groups admitted a
fit. The two additional grades of every nomination agreed.

| Earlier panel and type of group | Screened | Fits | Chosen bound passed | Bound rejected | Simple pair passed |
| --- | ---: | ---: | ---: | ---: | ---: |
| Development teams | 8 | 0 | 0 | 0 | 0 |
| Development failed subsets | 8 | 0 | 0 | 0 | 0 |
| Development pairs | 199 | 5 | 5 | 0 | 5 |
| Transfer teams | 10 | 0 | 0 | 0 | 0 |
| Transfer failed subsets | 10 | 2 | 0 | 2 | 2 |
| Transfer pairs | 720 | 26 | 13 | 13 | 16 |
| **Total** | **955** | **33** | **18** | **15** | **23** |

The bound missed or was rejected in 937 groups. The simpler control
did better. It used one minimum or maximum over two failed versions
in each of 32 groups and left 932 groups unsolved. In a follow-up
calculation **after seeing the grades**, trying the first fitting pair
and falling back to the simpler bound when no pair fit would have
passed in 24 groups. These were 19 distinct combined programs across
six functions. Each used at least one discarded search proposal.
This is a policy choice for future evaluation. The original bound
and pair results above remain the fixed comparison. Group overlap,
the earlier screen and the extra work prevent a claim of a general
success rate or a win at equal budget.

The one additional success was group 69 on task 159, which starts with
the Code Llama 7B and Phind Code Llama 34B v2 submissions. Neither
original nor any earlier proposal passed all 18 public examples. No
pair of usable results could fit all 36 output positions. Both bounds
passed the 18 public and 128 further examples twice. Three submissions
outside this group already passed the public examples.

### Withholding one worker

The [withholding test](lattice_holdouts.py) checks whether a worker
supplies everything missing for a fit on the public examples. Groups
and withheld implementations overlap. Only complete, order-compatible
columns count. There were 62 cases with an existing fit after removal
in the original set and 302 in the second set. They are excluded below.

| Programs available | Checks without an existing fit | Worker sufficient | Insufficient | False accepts using just the short witness | Sufficient workers lost by requiring exact answers |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original group | 6,131 | 32 | 6,099 | 1,955 | 30 |
| Including earlier trials | 10,838 | 27 | 10,811 | 363 | 14 |

The full inequality task matched a separate intersection check on
every withheld column. In the second set 114,432 of 272,242 positions
had no output restriction beyond comparability. No successful withheld
program was wrong at **every** position. The example above illustrates
a possibility, separate from what occurred in this study. The result
verifies the task definition. It does not show how often another agent
can solve it or how often a public fit will generalize.

### Measurement costs

| Stage | Process elapsed seconds | User plus system CPU seconds |
| --- | ---: | ---: |
| Replay originals and extract comparisons | 2,209.08 | 68.97 |
| Generate and publicly run 25 distinct programs | 371.58 | 16.43 |
| Separate grade with repeats and agreement check | 899.26 | 25.13 |
| Reconstruct the earlier trials with the historical planner | 1,663.05 | 36.90 |
| Replay trials and publicly run 82 distinct programs | 2,059.51 | 52.81 |
| Second grade with repeats and agreement check | 2,494.44 | 59.11 |
| Withholding tests, first and second sets together | 100.12 | 3.45 |

Times are process measurements on a shared Apple silicon host. Some
processes overlapped and elapsed times varied greatly with contention.
The compressed records include internal clocks that exclude interpreter
startup and final writing. The methods share executions of identical
generated code within each problem. The two earlier public searches
also cost 993.08 and 42,042.08 seconds of charged work (68.76 and
1,644.68 CPU seconds). The second used concurrent processes and took
19,398.38 seconds of calendar time. These totals cover all groups in
the earlier experiment. No marginal cost per selected group or original
inference costs are known. Recovery made zero model calls.

## Reproduce

Use Python 3.11+ for the offline recount. The first two commands verify
the saved comparison masks, formulas, clocks and repeated grades against
the original records. The last two test the one-worker requirement.

```sh
python3 -B -m bench.verify_lattice
python3 -B -m bench.verify_lattice_tail
python3 -B -m bench.lattice_holdouts
python3 -B -m bench.lattice_holdouts --tail
```

For a full replay, use CPython 3.14.7, Wasmtime 52.0.1, a full Git
history and the [archived inputs and isolation instructions](COLLECTIVE.md).
The commands below use three isolated source trees for the historical
planner, the first experiment and the follow-up. Use a fresh local
directory. The downloaded samples and reconstructed trial programs
remain private. Only the reviewed, pinned guest runs submitted programs.

```sh
set -e
d="$PWD/work/lattice-repeat"
mkdir -p "$d/first" "$d/old" "$d/next"
export MOSAIC_BENCH_DATA="$d/data"
python3 -B -m bench.collective_data --fetch
git archive bd69010 bench mosaic | tar -x -C "$d/first"
git archive b3c4c0b bench mosaic | tar -x -C "$d/old"
git archive 434233a bench mosaic | tar -x -C "$d/next"
cp "$d/next/bench/lattice_archive.py" "$d/old/bench/"
(
  cd "$d/first"
  python3 -B -m bench.lattice_inputs ../observed
  python3 -B -m bench.lattice_study ../observed --inputs ../observed/lattice-inputs.json.gz
  python3 -B -m bench.lattice_study ../observed --inputs ../observed/lattice-inputs.json.gz \
    --public ../observed/lattice-search.json.gz
)
python3 -B -m bench.verify_lattice --inputs "$d/observed/lattice-inputs.json.gz" \
  --public "$d/observed/lattice-search.json.gz" --grade "$d/observed/lattice-grade.json.gz"
(
  cd "$d/old"
  python3 -B -m bench.lattice_archive ../trials \
    ../next/bench/results/collective-development-public.json.gz \
    ../next/bench/results/collective-transfer-public.json.gz
)
(
  cd "$d/next"
  python3 -B -m bench.lattice_tail ../trials ../more
  python3 -B -m bench.lattice_tail ../trials ../more --public ../more/lattice-tail-search.json.gz
)
python3 -B -m bench.verify_lattice_tail --public "$d/more/lattice-tail-search.json.gz" \
  --grade "$d/more/lattice-tail-grade.json.gz"
```

The second run binds the original public columns from `7307f50`.
`0c16c19` and `434233a` freeze the two sets of nominations before
their new grades. Timing changes alter file digests on a fresh run.

## Installed CLI replay

Can the two failed submissions alone start this process? On the selected
task 159 case, yes. The [driver](lattice_cli.py) writes their normalized
functions as two patches against a stub and commits 18 literal unit
tests. It gives Mosaic **no prior trials** or reference implementation.
The test answers follow the documented allocation rule. The case and
its archival solution were already known. This is an integration test.

The first run ended inconclusively in 58.99 seconds when a generated
program referred to a missing local variable. We inspected it and
used [`--source-errors`](../docs/usage.md#when-a-test-crashes-inside-the-code-under-repair)
on a fresh ledger. A preliminary build succeeded in 133.93 seconds.
The build with the additional replay checks then produced this
[receipt](results/lattice-native.json).

| Stage | Observed effect | Elapsed / CPU seconds |
| --- | --- | ---: |
| Read and verify inputs and prepare the repository | Two patches, stub and tests | 32.34 / 2.07 |
| `mosaic rescue` | The submissions pass 5 and 13 checks. The two new proposals pass 0 and 9. The search exhausts this edit space. | 23.70 / 2.47 |
| `mosaic combine unit.py:eat` | It reads the tests, uses the 9-pass proposal together with both originals and passes twice. | 25.08 / 2.16 |
| `mosaic audit` on the combination | Reconstructs the chosen expression and checks both ledger records | 4.54 / 0.46 |
| Apply and exercise the result | 128 additional inputs and a grid of 262,144 inputs, twice each | 55.12 / 2.26 |

The complete process took 147.28 elapsed and 10.23 CPU seconds.
Recovery, including the initial discovery, launched 21 test or call
processes. These measurements include two orders of all 18 labeled
calls on every assessed implementation. The extra checks and fixed task
are independent of the generated program. They do not establish a
success rate on unfamiliar tasks. The original model calls were
archived and their costs are unknown.

### Why three contributors suffice

The input contains an initial amount `n`, a request `d` and the amount
available `r`. All are nonnegative integers. A correct implementation
transfers `min(d,r)`. It adds this amount to `n` and subtracts it from
`r`. The three implementations all conserve the sum `n + r`.

* The first one's first result is `min(n + r, d)`. This never exceeds
  the intended `min(n + r, n + d)` because `n` is nonnegative.
* The second chooses between `n + r` and `n + d`. It returns the exact
  first result whenever `r < d`.
* The third also chooses between those two values. It returns the exact
  first result whenever `r >= d`.

The second and third therefore never undershoot. One of them is exact.
The middle of the three first results is the intended value. Subtracting
from the same sum reverses the order and preserves the middle element.
The same operation on the second results gives the correct remainder.
The generated formula takes the maximum of all pairwise minima, which
is exactly this median. The argument covers all nonnegative integers
for these specific bodies, assuming ordinary Python integer semantics
and sufficient resources. No claim follows for negative inputs or for
an arbitrary combination passing the examples.

### Recheck the installed build

The selected arithmetic sources were reviewed before the native run.
It executes code with local permissions. As for the other examples,
use a suitable isolated environment. Use CPython 3.14.7, install the
checkout in a virtual environment and use the same pinned archive cache
as above.

```sh
python3 -B -m bench.lattice_cli work/lattice-native
```

The generated file is in the disposable `repo` under that directory.
The driver fails if the combination is missing, the contributor IDs
change, the audit fails or the additional inputs disagree.

## Can the three calls be eliminated?

For arithmetic code, each branch gives an expression in the inputs.
[Max-min representations](https://arxiv.org/abs/math/0009026) of
piecewise linear functions suggest looking for a smaller formula among
these expressions. We make no continuity assumption about workers. A
branch can jump at a boundary. The command checks a proposed replacement
against the actual combined expression, over an explicit integer domain.

Run the same [driver](lattice_cli.py) with `--simplify` to ask for a
shorter equivalent program on nonnegative integers.

```sh
python3 -B -m bench.lattice_cli work/lattice-short --simplify
python3 -B -m bench.verify_lattice_native
```

On the selected task, the first run with this option produced a
192-byte function in place of the 1,308-byte combination. The return
values simplify to

* the smaller of the initial amount plus the supply and the initial
  amount plus the request
* the larger of zero and the supply minus the request.

The [receipt](results/lattice-short.json) includes **352 certificates**.
The [standalone check](verify_lattice_native.py) uses only standard Python
and the recorded data. It binds the generated file to its source hash,
checks the contributors against the original public outcomes and
reconstructs the inequalities directly from the three reviewed branches.
It imports no optimizer and runs no worker program.

For each output, take each of the eight combinations of branches and
each of the two possible terms controlling the short expression. To
exceed the short expression one pair of workers must both exceed it.
There are three such pairs. To fall below it, one member of every pair
must be smaller. There are eight ways to select those members. This
gives 2 × 8 × 2 × (3 + 8) systems, including redundant cases and
infeasible paths. Ties may belong to multiple regions.

Every row is an integer linear expression that must be at least zero.
A strict inequality between integers requires a gap of at least one.
Each [infeasibility certificate](https://people.math.carleton.ca/~kcheung/math/notes/MATH5801/02/2_2_farkas_lemma.html)
supplies nonnegative integer multipliers. The checker adds the weighted
rows, requires every variable coefficient to vanish, and checks that
the remaining constant is strictly negative. Such a sum cannot be
nonnegative. Hence no disagreement of either kind is possible on the
stated domain. This is a proof of agreement between two programs in
a restricted arithmetic model. The separate argument about conservation
connects the median to the intended behavior.

The domain matters. With a starting amount of −2, a request of zero
and a supply of one, the median gives `[-1, 0]` while the short formula
gives `[-2, 1]`. Requesting an unrestricted integer proof for this
simplification fails. The ordinary command retains the original code
when there is no proof.

The shorter patch passed the same 18 public checks, 128 additional
calls and the full 64 × 64 × 64 grid twice. Its process took 149.14
elapsed and 9.42 CPU seconds including setup, local CLI search,
audit and the grid checks. Verification after applying the patch used
0.88 CPU seconds versus 2.26 for the larger patch in one run each.
End-to-end elapsed time was slightly higher. This one case motivated the
optimizer and is development evidence. The aggregate comparison above
was fixed before this work.
