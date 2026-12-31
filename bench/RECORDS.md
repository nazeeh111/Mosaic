# How much can one failed assertion tell us?

A service produces a record. One test compares it with the expected
record. Several submissions disagree with different parts of it. Can
Mosaic recover the complete record without splitting the test by hand?

## Development and prior evidence

The initial rule [splits edits](../docs/algorithm.md#one-equality-many-positions)
that the worker versions never distinguished. This works on constructed
independent effects. A private exploratory replay of the public portion
of the [nine-function study](LEARNED_ORDER.md) exposed a limitation.
Among 191 failed pools the initial rule and the one-bit baseline each
restored two functions in eight attempts. The earlier planner with 48
separate outcomes restored 69. Several changes can affect the same
output, and a value can improve without ever matching.

We tried fifteen variations on those development cases, including votes,
joint moves, single edits, binary and quantized distances. We retained
the existing [paired distance rule](../mosaic/distance.py) as a fallback
for overlapping effects. In that exploratory replay the combination
restored 95 original files byte for byte. The earlier custom checker
with separate distances restored 97. These development counts are
author-reported. The following experiment uses different functions.

## Frozen transfer design

The [input generator](record_inputs.py) pins ten files in
[CPython 3.14.7](https://github.com/python/cpython/tree/v3.14.7/Lib).
We inspected source, potential mutations, test names and the number of
eligible changes before running the comparison. These ten functions
were absent from the earlier studies. Other functions from the same
project, including `colorsys`, have appeared before.

| Module | Function | Eligible changes |
| --- | --- | ---: |
| calendar | timegm | 5 |
| statistics | quantiles | 10 |
| colorsys | rgb_to_hls | 10 |
| heapq | nsmallest | 4 |
| difflib | _format_range_context | 5 |
| fractions | _round_to_exponent | 5 |
| ntpath | join | 9 |
| pydoc | cram | 4 |
| pprint | _wrap_bytes_repr | 6 |
| enum | _is_sunder | 4 |

Keep the twelve draws 412101 through 412112 on each function. Draw
three or four faults, capped at one fewer than the number of eligible
sites. Each allowed token change affects at least one of the 48 public
cases when applied alone to the original. Draws can repeat a source.
All four [scripted workers](kernels.py) pursue twelve public inputs
apiece. Record every proposed edit, including those immediately undone.

The [driver](record_study.py) asks for the entire ordered list of 48
outcomes in a single equality. Each outcome holds the return value or
an error category for a bounded set of exceptions. Only the original
reference supplies expectations. The in-process driver calls the same
comparison helper as the Python test adapters. It bypasses discovery,
individual test processes and Git transport. Separate integration tests
exercise both adapters. No model is used in generation, recovery or
grading. Inference cost is zero. Local machine cost is unpriced.

* Keep all draws. Set aside pools with any original public success
  when counting recoveries. Use eight additional distinct trials and
  stop on the first complete pass. Leave reduction off.
* Give **record** the same equality and use both position agreement
  and bounded disagreement. **Binary** receives the same positions
  with every nonzero difference reduced to one. **Pass** sees only
  the verdict. **Tips** uses the record strategy on the four final
  worker states. The other arms have all recorded states.
* Give whole-program unions, greedy search, evolution, paired edits
  and adaptive search all 48 separate verdicts. Give **distance** an
  additional custom distance for each of those examples. This is the
  strongest comparator in the earlier nine-function study.
* Seal every public decision before drawing the next 64 examples per
  function. Reconstruct programs using changed lines independently
  of the solver. Verify every public measurement. Test public passes
  on the 64 reserved examples. Repeat selections and failed witnesses.
  Report wrong selections, misses, exact source restorations, timing
  and test counts. Count a multi-worker result only if no single
  history supplies every selected edit.
* Include worker generation, all search measurements, reconstruction
  and verification. Methods share the original draws and verification
  work. Rotate search order. Report wall and CPU time separately.

This is controlled fault injection on real code. The workers have a
limited vocabulary and part of the reference behavior. A public pass
can still fail elsewhere. These draws cannot estimate the performance
of model agents on issue trackers.

## Public choices before the additional checks

The [public choices](results/records-search.json.gz) have canonical hash
`5dc0d0a2101f047ffd10055b6e8a8312d6635544d121beaddb89e451c9f5c676`.
Forty draws included a passing input. The other 80 had 979 worker
programs counted within pools. Record and custom distance nominated
answers for the same 61 of 80. Binary reached 47. Pass reached 16.
Tips reached 11. **All 357 record proposals used the paired fallback.**
No benefit of independent splitting is established here. Public choices
still require verification.
