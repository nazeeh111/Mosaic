# Repairing programs when every submission failed

This is a development follow-up to [the 68-task archive](COLLECTIVE.md).
Take every task for which **none** of the admitted normalized programs
passed the public examples. There are eight such tasks across the two
original cohorts. The 99 distinct programs in those pools and results
for the previous eleven methods were available during design.
Several prior results, including whether any original passed the full
suite, were known. These eight tasks are now development data.

## Rules

Look at the [source transformations](loop_rules.py). They do not know
task names, problem numbers, expected answers or input examples. Their
design was informed by specific failures. A prototype on task 130 tried
several variants on the public examples before this comparison.

* **Lift.** When a loop appends an index to a returned list, try applying
  the endpoint to every returned element. This can remove incorrect
  values introduced by the seed. If a loop rejects on its first
  violation, try allowing one violation. These are single-source edits.
* **Retime.** For an incrementing counter equal to the length of a list,
  recognize two branches, each appending one element. Suppose one branch
  reads an element that has yet to be written. Check every possible
  counter remainder on that branch. If the referenced index always
  belongs to the other branch, and that branch computes a formula of
  just its index and constants, try substituting the formula at the
  requested index. The test only establishes which formula applies if
  the sequence continues. The repair still has to earn the intended
  behavior at the boundary.
* **Splice.** Keep the host's input guards and seed. Borrow a peer's
  loop, aligning its variable names and starting index to the host.
  Require enough seed values for every backward read. Leave any future
  read unchanged.
* **Combine.** Apply both the splice and substitution.
* **Tune.** Use one implementation at a time. After the substitution,
  try adjusting the loop endpoint, exchanging division for floor
  division or vice versa, and doing both. This is a strong control for
  the case that motivated the two-source repair.

Give every rule the same pool and up to eight new distinct proposals.
Rank hosts by public pass count, shorter source and then digest. Test
new proposals in the [same WASI guest](collective_runtime.py) with the
same source filter and exact, recursively typed comparisons. Charge a
repeated identical candidate only once physically. No model runs in
either stage. Original model prices and latencies are unavailable.

## Public decisions before the new grade

The [public file](results/loop-search.json.gz) has canonical SHA-256
`322a0990991b1a8d313e4cc647d4fab069f3f9baa6feef9072a8ff2abc89067d`.
Of 20 proposal requests there were 18 distinct programs. Lift nominated
one on task 96 on its first request and one on 109 on its second.
Combine nominated one on task 130 on its first request. Tune reached
the same bytes on its fourth. Neither pure substitution nor splicing
alone reached a full public pass. The rules abstained on all five other
tasks. The grade will regenerate every proposal and run every one twice,
including failed controls. Only a public nomination can earn a recovery.
