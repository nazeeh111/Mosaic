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

## Results

The budgeted and full methods found **the same 13 programs in 24
histories**. Every nomination restored the original functions byte for
byte. All 8,448 reserved examples across those programs passed in each
of the two layouts. The checks reuse examples across histories. Eleven
histories yielded no solution from any strategy.

Both the one-file and multi-file searches used 1,216 non-base program
evaluations. The full replay used 5,997. At 64 trials the quick policy
needed no direct measurements of the individual submitted programs.
The separate full replay is what establishes that every original failed
here. Before deployment a user may reasonably prefer those extra checks.

The next table gives accepted counts at each paid program limit. Each
group has 12 histories. Counts include all non-base programs requested
by a policy, even when an earlier policy has already tested the same
content. The higher-budget full replay is shown separately.

| Group and strategy | 8 | 16 | 24 | 32 | 48 | 64 | Misses | Paid programs | Wall / CPU seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Libraries, Quick | 0 | 0 | 1 | 4 | 7 | 8 | 4 | 535 | 36.96 / 1.55 |
| Libraries, joined | 0 | 0 | 1 | 4 | 7 | 8 | 4 | 535 | 130.31 / 4.50 |
| Libraries, joined without boundaries | 0 | 0 | 0 | 0 | 0 | 0 | 12 | 768 | 97.57 / 3.47 |
| Libraries, index order | 0 | 0 | 0 | 0 | 2 | 6 | 6 | 693 | 44.70 / 1.97 |
| Libraries, no split questions | 0 | 0 | 0 | 0 | 0 | 2 | 10 | 755 | 672.78 / 22.88 |
| Libraries, adaptive from base | 0 | 0 | 0 | 0 | 0 | 0 | 12 | 768 | 815.40 / 27.38 |
| Libraries, true map | 0 | 0 | 1 | 6 | 8 | 8 | 4 | 493 | 425.81 / 15.23 |
| Utilities, Quick | 0 | 0 | 0 | 0 | 3 | 5 | 7 | 681 | 72.87 / 3.04 |
| Utilities, joined | 0 | 0 | 0 | 0 | 3 | 5 | 7 | 681 | 610.64 / 18.38 |
| Utilities, joined without boundaries | 0 | 0 | 0 | 0 | 0 | 0 | 12 | 768 | 516.15 / 16.00 |
| Utilities, index order | 0 | 0 | 0 | 0 | 2 | 4 | 8 | 710 | 74.97 / 3.35 |
| Utilities, no split questions | 0 | 0 | 0 | 0 | 0 | 0 | 12 | 768 | 1,368.36 / 43.78 |
| Utilities, adaptive from base | 0 | 0 | 0 | 0 | 0 | 0 | 12 | 768 | 925.18 / 29.41 |
| Utilities, true map | 0 | 0 | 0 | 1 | 5 | 5 | 7 | 642 | 951.70 / 31.91 |

Full replay paid for 2,565 and 3,432 programs, taking 145.58 / 5.29
and 336.05 / 11.57 seconds. Quick reached only one solution at the
ordinary CLI budget of 24, so the workload matters. Giving the search
the true map saved 81 more program requests. The fallback still spends
time seeking a valid alternative on difficult cases. Grouping by function
eliminated a major limitation of this experiment's unsplit file control.
The joined search cost substantially more planning time. All cases have
separable component checks and one simple joint check. General interacting
systems need their own comparisons.

Policy clocks include planning and distinct component evaluations for
each strategy, including the base. The same execution time can be charged
to several strategies. Generating worker histories cost 21.34 / 1.06
and 61.17 / 2.33 seconds. Checking the quick winners in both layouts
took another 2.48 / 0.14 and 0.66 / 0.09 seconds respectively. With
shared measurements across policies the physical search recorded
7,040.38 / 231.86 and grading 3,145.86 / 212.77 seconds. The outer
commands reported 7,123.58 / 235.43 and 3,166.17 / 214.12. High
and changing host load limits timing comparisons. No model ran, and
hardware costs and earlier exploration are excluded.

## Reproduce

Run `python3 -B -m bench.verify_quick` to rebuild the table from the
recorded answers offline. Use `--json` for counts, individual validation
times and paired comparisons. The verifier recomputes program verdicts
from component measurements. It does not run the sources.

For a live replay use the [pinned checkout](https://github.com/nazeeh111/Mosaic/tree/1b25663fedeba9fcb2e60e82f2c059846297b03d)
with Python 3.14.7, the two sets of reviewed public inputs and a new
directory. Keep these earlier runs separate from new development.

```sh
python3 -B -m bench.quick_study search work/limited
python3 -B -m bench.quick_study grade work/limited --public work/limited/quick-search.json.gz
```

On a current checkout pass the two new files to `bench.verify_quick`
using `--public` and `--grade` to check a rerun with its own timings.
