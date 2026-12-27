# Can a failed program tell us which edits to keep?

[Runtime partitioning](REGRESSION_STATES.md) proposed two guards that
passed the archived test suites and failed additional inputs. This
motivates a more conservative experiment. Reuse only source edits
already made. Move them between versions according to the sets of tests
that executed the changed regions.

Two programs A and B pass different checks. Let L be the checks only A
passes and R those only B passes. For each local change, find its span in
**both** versions, including line shifts from previous edits. Pool the
checks reaching the two spans. Transfer A's choice to B if L reaches
the region and R never does. Reverse the direction under the opposite
condition. Leave regions reached by both or by neither unchanged.
Test the combined transfer and alternatives grouped by the same evidence.

This is a heuristic. A test can depend on a definition executed before
the test started, a worker in another thread, or a branch it never reached.
A differing region can affect line coverage elsewhere. Do not prune any
part of the solution space from a missing hit. Keep the outcome and
the profile separate. Require an uninstrumented replay of proposals.

The starting cases are the three calibrated episodes from the previous
experiment. Reuse the sealed controls, collect two new public profiles and
require the same verdicts. Score the proposals up to a maximum of twelve,
with no fallback. Keep abstentions. Compare original and new solutions
under the archived tests and the additional grids. All three issues,
including the broader counterexamples and two upstream implementations,
were known when this rule was designed. These are development data.

For a separate test, expand to the 30 earlier archives on these same
three tasks. Use the same paths including all earlier files in scope.
Require a nonempty applicable complete patch, the same exclusion rules
as [the original study](EXPANSION.md), plus the later Gemini terminal in
every pool. Retain all exclusions. Seal decisions before reading any new
full-suite comparison. Order public tests by stable ID. Compare adaptive,
paired, additive, crossover and mutation, consensus and this rule using
seed 378 and twelve new distinct trees. Apply no reduction. Charge a
separate public profiling call per version to the new rule. Use the first
passing public candidate from each method, trace every miss, confirm
acceptances with fresh independent checkouts. Distinguish a passing
input from a new program. The pools are new. The issues are familiar.

Related work includes [dynamic refinement for semantic history slicing](https://liyiweb.com/files/Li2016PSH.pdf)
and [regression test selection during patch validation](https://arxiv.org/abs/2105.07311).
Here the role of execution data is to choose which program to build,
with full independent checks still required.

### Follow-up on incomplete grades

The first enlarged trial on 16560 had six ungraded submitted trees.
Twelve other input trees, including the later Gemini submission, each
failed at least one test. The coverage proposal passed all 74 mapped
tests in two processes and matched all 600 extra comparisons. Keep that
trial's incomplete-pool classification.

Replay the six unavailable inputs, with the nominated patch as a
setup control, twice from freshly extracted upstream test checkouts.
Verify every Git application. Record launch and build errors separately.
An exception counts toward a reproducible source failure only if
the error category agrees across attempts, both candidate controls
pass, and the traceback identifies one of the editable files. Inspect
the actual cause as well. A timeout, missing dependency or inconsistent
result leaves that attempt ungraded. No model calls or new search.
