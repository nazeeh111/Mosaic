# What can several wrong programs agree to do?

Suppose two implementations give integer results. One always
overestimates the requested answer, and so does the other. If one of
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
