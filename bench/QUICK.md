# Search before replaying every commit

An agent can change one line, try it and undo it. The same happens on
dozens of files. Replaying every intermediate tree before trying any
repair can dominate the cost, even with [batched Git reads](HISTORY.md).

`mosaic rescue --quick` keeps the full history, then budgets submitted
programs and reconstructed ones together. It tries frequent edits
from different functions or files in one experiment. For each edit
in decreasing frequency, try it alone and then with each higher-ranked
compatible edit. Each check that changes its answer suggests a set of
possible causes. Prefer explanations where just one local version
has ever passed. Retest half of those versions while trying new
edits elsewhere. When no such explanation fits, consider regions
with multiple working versions. An accepted program must actually
pass and survive fresh confirmation. Unchecked inputs cannot support
the claim that every attempt failed.

On a previously exposed [216-commit fixture](HISTORY.md) the first
prototype reached the same patch after 32 new proposals. It spent
18 more on deletion tests. Including the base and confirmations there
were 53 test processes with the quick strategy and 204 in the full
replay, plus one discovery each. The CLI clocks were 249.26 and
777.21 seconds on a shared host. All 177 non-base inputs remained
ungraded in the quick report. This is a development example.

## Protocol before testing new histories

Use four local workers, two faults per function and 48 examples per
function. Repeat on 12 new histories of the [nine libraries](learned_order_inputs.json)
from the previous trial with seeds 387001–387012. Separately try 12
more histories of [twelve utility functions](kernels.json) with seeds
390001–390012. The utility code has appeared in other Mosaic
experiments. Its outcomes under the quick policy are new.

Development compared edit frequency, local support, inferred persistence,
and several ways of allocating split questions on seeds 378001–378012.
The chosen policy recovered nine single-fault and six double-fault
development pools at 64 proposals in the prototype. That outcome
informed the budget. Both input sets also had a driver preflight
on seed 378002 before the new trials.

Give each method a shared base check plus at most 64 distinct new
programs. Also report results at 8, 16, 24, 32 and 48 proposals. Do
not expose a list of correct edits or consult extra examples to choose.
The utility generator prepares all the examples at initialization,
including the reserved ones. Only the first 48 are scored during
search. Freeze all choices before a separate replay and grade.

* Run Quick with one file per function, and on the same tasks packed
  into one Python module. Disable function boundaries in a third arm.
* In the multi-file layout, try the same planner in edit index order,
  remove the deliberate splits, and compare with ordinary adaptive
  proposals starting from the base alone. For a privileged control,
  use the true test assignment and the same ranked edit streams.
* Include the full replay policy. Charge all unique historical checks
  in addition to its 64 new proposals. Report it as a higher-budget
  reference. All other methods pay for any submitted programs they
  execute. Record misses, raw timings and the number of distinct
  programs, including earlier programs reused by a competitor.
* Reconstruct the history and replay the decisions in the grade.
  Test each nominated program on 64 other cases per function, both
  in isolation and compiled as a combined module. Any disagreement
  invalidates the corresponding nomination.

These trials use source from real projects, synthetic faults, simulated
workers and repeated test panels. They cannot establish a field success
rate or a model ranking. No model inference is required.

## Frozen public choices

The [public record](results/quick-search.json.gz) has canonical digest
`df3c1bc6269bf334bd94a87f25f359ffe2948694ac006a0507fdfb8f3e86d344`.
It contains all 24 histories and the eight policies per history.
The implementation and experiment were fixed at `1b25663`.
The grade will rebuild all decisions before checking the other examples.
