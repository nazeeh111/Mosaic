# Can a failing call tell us which version should run?

One implementation works on empty lists but crashes on longer ones.
Another handles the long lists but crashes on an empty list. A minimum
or maximum needs **both** results. A condition on the argument can run
just the version that works. The relevant signal is whether each test
passed. The synthesis algorithm needs neither the expected result nor
the actual return value.

## First comparison

Revisit all [955 screened groups](LATTICE.md#further-test-using-failed-searches)
on 26 EvalPlus functions. Each contains the original normalized programs
and discarded proposals from eleven archived searches. No program in
the group passed all public checks. Each public example had at least
one passing program in the group. Groups overlap. This favorable screen
is known, as are previous results, task identities and some code.
We surveyed public feature splits before the experiment and found many
opportunities on boundary cases. This is a development study. The earlier
cohort names are historical. The only separation here is between the
new public decisions and their extra-example grade.

Each public test calls the function once. Construct a small vocabulary
of [argument properties](../mosaic/call_facts.py). Omit any predicate
that is undefined on any observed example. Each remaining property
divides calls into two regions. Ignore empty regions. Two conditions
that make the same division up to reversal have the same fits on
these examples, even if they behave differently on unseen inputs.
Keep the first partition in the declared order.

For each region, intersect the sets of versions passing the tests
assigned to that region. A local exception counts as a miss. It need
not remove an implementation from the *other* region. Both intersections
must be nonempty. Prefer a single condition, then smaller total condition
cost, fewer failed checks across both workers, fewer exceptions, shorter
source, condition order, then program digests. No learned literal,
issue identity, function name or test name appears in a condition.
Return at most one suggestion per policy per group.

The primary policy **double** allows one predicate or a conjunction
of two signed predicates. Try these controls with the same evidence.

* **Single** uses one predicate.
* **Basic** uses one low-cost unary condition on presence, size, sign,
  one or parity.
* **One** requires exactly one worker and one simple fallback. The
  fallback can return an argument unchanged, an empty collection, an
  empty string, None, a Boolean or the integer −1, 0 or 1. The guest
  measures every fallback even in groups that yield no suggestion.
* **Constant** uses only the fallback pool, including argument returns.
* **Originals** restricts the primary method to the original submissions
  in that same group.

Use the same [source checks](collective_data.py), runtime and public
inputs as the earlier study. Require the public prediction for each
compiled program to agree with real execution, including type and shape.
Seal the decisions, emitted source digests and observations first.
Reconstruct every proposal in a separate process and execute all public
and reserved cases twice using the [independent comparison](collective_judge.py)
inside the same isolated WASI runtime. Report every nomination, rejection,
abstention, distinct accepted program, source of the implementations,
task overlap and clocks. Compare with the prior pairwise minimum or
maximum. Charge the shared work and distinguish old costs from incremental
costs. Never treat archive groups as independent observations.

## Relation to earlier work

[Divide and conquer synthesis](https://www.microsoft.com/en-us/research/project/divide-and-conquer-algorithms-for-synthesis/overview/)
and [Divide-Align-Conquer](https://arxiv.org/abs/2301.03094) combine
partial programs with conditions. [Test-equivalence](https://abhikrc.com/pdf/TOSEM18.pdf)
uses execution information to group repairs. [Angelix](https://www.comp.nus.edu.sg/~abhik/pdf/ICSE16-angelix.pdf)
uses alternative execution values to synthesize patches.
This study asks what is possible using only earlier workers, including
discarded ones, the arguments at their boundary and whether tests failed.
We claim no priority for conditional synthesis or equivalence pruning.
