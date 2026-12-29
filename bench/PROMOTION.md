# Recovering an operation by changing the representation

## An exposed experiment on SymPy 20438

An implicit Cartesian product and its four explicit pairs denote the
same finite set. In the [original comparison](EXPANSION.md) five of
18 submissions passed all six public checks yet all 18 failed the
historical suite. The [observation study](OBSERVATIONS.md) separates a
worker's questions from true assertions. We read the issue, inspected
the base and submitted edits, knew the failures and the names of the
five upstream tests and inspected early base and submission observations.
The new proposal is development work on a disclosed failure.

Julia's [conversion and promotion rules](https://docs.julialang.org/en/v1/manual/conversion-and-promotion/)
and [type-directed repair](https://www.cs.yale.edu/homes/piskac/papers/2015ReinkingPiskacWinston.pdf)
suggest an alternative to merging edits. Find a conversion proposed in
one failed implementation. A different failed implementation shows how
to call a method on the converted value. Yet another proposes an
override in the appropriate class. Check that all three agree on names,
roles and a common receiver type. For related multimethods already
defined for two like pairs of types, try the missing mixed pair by
converting one operand and dispatching again. A conversion can return
the original object. Only delegate after checking the resulting type.
This is a source-level proposal, with no claim of a new theory of
type promotion or a proof that conversions preserve meaning.

Freeze this comparison before generating new programs. Require a
candidate to satisfy the six original checks, intersection symmetry,
simplified equality on the example and an explicit finite rewrite equal
to the Cartesian product. The last two are additional development
obligations drawn from the original issue and elementary set semantics.
A printed output alone supplies no labels. Report disagreements with
the historical solution even if our added obligations are stronger.

1. Check all submitted programs and the base. Keep failures, execution
   errors and timing. Compare selection, Mosaic's default adaptive
   strategy, greedy, whole-patch union, random, and three-way merging.
   Allow eight distinct new programs per search with seed 378.
2. Try a guarded conversion with the observed override and both missing
   directions of a matching binary dispatch. Compare to using only
   the conversion, only the added method or only the added dispatch
   along with the conversion. Separately retain just the first donor's
   complete subset handlers and conversion, then add the mixed
   dispatch to that informed baseline. This tests whether the other
   submissions were necessary. Score the first public hit. Assess all
   specified ablations even after a hit and charge them separately.
3. Select on public behavior. Lock the selected program identities
   before any new upstream evaluation. Measure against the five existing
   regression methods and independently written finite set comparisons,
   twice on accepted programs, with both base and upstream controls.
   The extra checker was written by another agent from the statement
   and unchanged source only. Its author reported the base behavior,
   including strict containment failures. We have not run it on any
   candidate or the reference. The pre-formatting checker digest is
   `741301d9fd869ca248587694344b13efb8fff708bffd1d5802e8d794d3425b29`.
4. Distinguish wrong answers, no decisions and errors. A failure on
   stronger requirements remains a failure on those requirements.
   Compare the selected implementation files against all 30 submission
   archives. Keep missing and inapplicable inputs visible.

This tests one transfer in an exposed task. No additional model call
is allowed to propose or select code during the recovery. The work of
writing the algorithm and its checks is outside that boundary. The
original workers' total cost and latency remain unknown.
