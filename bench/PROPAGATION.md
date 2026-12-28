# Repairing gaps outside the donated edits

## Design before execution

The historical expansion study includes two useful development failures.

* On Django 15103 all seven distinct patches add a default to a function.
  Its forwarding wrapper in another module still requires the argument.
  The original issue-only checks and their outcomes are known. No earlier
  method in the study solved it.
* On SymPy 15809 agents change a rejection where a later identical guard
  returns an identity value. Prior crossover found a public and upstream
  pass on its twelfth proposal. That answer had redundant branches and
  disagreed on the wider grid. The old grid and the earlier results are known.

Use the *existing* archive pools, file scopes, base commits and public
tests. These are known examples used to design two transformations.
No claim of a new holdout. Both use code in the pinned base and donors
only. Avoid project names, issue IDs or test names in the algorithms.

1. Look for optional arguments added by at least two distinct snapshots.
   Try propagating a literal default through a directly imported forwarding
   function. Require a positional call preserving all arguments and no
   other work in the wrapper. Keep its own annotations and decorators.
   Use an actual improved implementation. When retaining a sentinel default
   such as None prefer a donor that explicitly tests identity with that value.
2. If at least two snapshots edit the same raising statement, find an
   identical guard with a simple return later in the same function. Copy
   that return to the earlier guard. Report the base as the code source
   and the attempts as localization evidence. Compare with deleting the
   earlier check. Neither operation is appropriate without new executions.
3. Apply automatically only by opt-in. Try these proposals when a check has
   never passed. With identical checks and attempts, record where the new
   mechanism abstains on the other calibrated historic, transfer and
   expansion pools. Do not charge an abstention as a success. Use all 20
   scored pools for the eligibility screen. This is not a new benchmark
   of the fallback search. A positive result in any new location requires
   a separate verification before it can count.
4. For the two targeted issues compare full adaptive search, paired edits,
   consensus, whole patches, and crossover with mutation with and without
   the new vocabulary. Reuse original results only as labelled historical
   observations. Budget 12 additional programs per method, including
   reduction, seed 378, with actual execution from fresh Git patches.
   Seal all decisions before independent grading. Retain unknowns, rejected
   programs, shared costs and original charges where known. Use the upstream
   controls, the submitted pool, two fresh confirmations per candidate,
   and a separate wider comparison. No model calls during search.

## Behavioral challenges

For Django, compare the helper, its public filter and template rendering
across omitted, None, empty, ordinary, non-ASCII and markup-bearing IDs,
including false values. Use JSON values with Unicode, quotes, ampersands,
and closing tags. Check for a single element, JSON round trips and rendered
attributes. Compare to the pinned upstream repair. Explicit None and omitted
values are distinct from empty strings. Report any reference disagreement.
For SymPy repeat [the existing grid](expanded_edges.py) on the recovered
source and reference, including subclasses and unevaluated calls. Test
both the returned value and its printed representation. Disclose the
result of the simpler deletion alternative.
