# Can we prove the smallest missing behavior with fewer executions?

A quick failure can eliminate a candidate but cannot by itself tell us
which failed candidate is closest. A missing expensive observation might
also change the smallest group of behaviors that has never passed
together. Estimate the savings when both claims are required.

## Replay of measured outcomes

Use **every** search trajectory in the ten-case revised replay and the
four-case prospective replay. For each issue and each strategy, keep the
exact order of distinct trees and their full public outcome sets. These
are already known data. Make each obligation the only early check in
turn, and count a later batch as one evaluation of all remaining checks.
Observe the base in full. If a tree failed early it may skip the batch.
Keep a known pass only when every check passed. Compare to

1. running both stages in full for every tree, and
2. fail-fast with a complete second pass on all unresolved searches so
   that their best witness and minimum core can be reported.

On a search with no success, require the identical deterministic nearest
witness, a fully measured witness, an incompatible set intersecting every
known failure set and a measured example for every one-element deletion.
Verify minimum cardinality against enumeration of *all check subsets* on
the full table. A different minimum core is acceptable. For a success
require the exact set of passing trees. Charge one early call for each
tree, one later call for every full observation, and another early call
for a full recheck of an earlier partial row. Also report expensive calls
alone. This tests the evidence procedure with fixed inputs only. It
does not estimate which proposals an adaptive search would choose under
partial feedback. Do not infer elapsed time from splitting a single
archived batch.

## Live end-to-end diagnostic

Use only the original 14 Django 14631 submissions and the previously
studied public issue checks plus the hidden-initial regression from the
unmodified repository and a file-default behavior. Compare evaluating
both individual regressions eagerly with deferring them. Search limit
12 proposals with reduction, seed 378, adaptive and paired. Check the
actual result against a fresh acceptance contract and the full 120-test
forms module, including the four file-default observations. Include
unsuccessful methods. Count child processes, elapsed time and measured
candidate verdicts. The independent gate still runs in full. This is
a known-case performance study. It cannot revise any transfer outcome.

## Cost correction after the first replay

The original implementation at `061774a` repeated the early prefix when
completing a partial row. This made the total worse despite reducing later
batches. Retain that count. A revision can execute just the absent commands
when the ledger supplies the same tree and fingerprint, binding the derived
result to the earlier record. Count the original and revised totals
separately. The same observations, rules and verification tests apply.

Rows in the compact dataset are ordered by query index. Both the complete
reference and the partial procedure use the ordinal as a local mask for
breaking ties. Real runs use the actual edit masks. Use the index as a
deterministic surrogate in this replay only.

## Reproduce the live diagnostic

Use revision `0940a5c` with the native environment described in
[the experiment guide](README.md). Prepare dependencies and the original
sources and inspect the submitted code. Run `python3 -B -m bench.defer_live`
in that checkout. Its generated trial directory contains a seal of all
four decisions, a separate audit for each proposed solution and the
combined `comparison.json`. The [published copy](results/defer-live.json)
retains each timed command count and the per-tree known and unknown masks.
All four runs made zero model calls. Original agent time and cost remain
unobserved. Timing excludes archive preparation. The independent audit
adds time after search. A budget miss has no solution to certify.
