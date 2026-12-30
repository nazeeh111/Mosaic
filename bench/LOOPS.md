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

## Results

**Three previously unsolved pools yielded new programs.** Each passed
all public and reserved cases twice. A separate implementation of the
comparator then reproduced the full result twice on the original panels
and tested the new programs and all admitted inputs on 925 additional
examples. The three repairs each passed their additional panel twice.
All earlier outcomes remain development information.

| Problem | Admitted programs | Best original, public | New program, public + reserved | Additional examples | Successful rule |
| --- | ---: | ---: | ---: | ---: | --- |
| 96 | 5 | 11 / 22 | 136 / 136 | 28 / 28 | Lift, strict result boundary |
| 109 | 13 | 12 / 17 | 145 / 145 | 873 / 873 | Lift, count violations |
| 130 | 9 | 2 / 22 | 105 / 105 | 24 / 24 | Combine and Tune, identical bytes |
| 124, 132, 140, 147, 163 | 72 | — | No proposals | No follow-up | All abstained |

[Separate checks](loop_checks.py) used direct divisor enumeration for
96, a search over rotations for 109, and a closed form for 130.
They tested small integer bounds and permutations up to length six,
removing all examples already in either original panel. For the odd
index `2k+1` of the sequence, summing the two neighboring even terms
adds `2k+3` at each step from the initial odd value 3. This gives
`(k+1)(k+3)`. The reference in the archive also agreed with these
specifications on every additional example.

On task 130 the host came from Code Llama 34B and the loop from
Code Llama 13B. Both passed only two public examples. The combined
repair reached all 22 on its first trial, while substituting the
closed formula in the host alone still passed two. Applying both
endpoint and division mutations to that same host reached the
**identical** combined source on trial four. Counting equal small
integers and floats as numerically equivalent also lets a single-source
substitution pass all 105 archive examples. This last sensitivity check
normalizes lists of small finite numbers to floats. It does not
change the primary score. The two-source result demonstrates
reconstruction, with no extra task solved over the single-source rules.

### Costs and misses

| Strategy | New requests | Pools with no proposal | Accepted / 8 | Unsuccessful / 8 |
| --- | ---: | ---: | ---: | ---: |
| Lift | 3 | 6 | 2 | 6 |
| Splice | 8 | 7 | 0 | 8 |
| Retime | 4 | 7 | 0 | 8 |
| Tune | 4 | 7 | 1 | 7 |
| Combine | 1 | 7 | 1 | 7 |

The eleven earlier policies together requested 472 proposals across these
same eight complete failed pools, with no public solution. These include
the earlier composition, rebase, local mutation, evolutionary and paired
policies. Those policies had been frozen before this analysis. The loop
rules were designed with knowledge of the failures. This comparison
does not estimate out-of-sample improvement.

Search recorded 477.05 wall and 25.41 CPU seconds, including 247.70 /
18.01 for setup. The [first grade](results/loop-grade.json.gz) recorded
421.20 / 23.74 and the [separate check](results/loop-extra.json.gz)
576.66 / 28.91. The measured sum is 1,474.91 / 78.07 seconds. Clocks
include creating the private guest and starting sessions even for
unproductive tasks in search. Requests can reuse measured answers.
The original public table was already available. For context, generating
the earlier complete 68-task comparison, including many other pools,
used 43,035.16 wall seconds summed across workers and 1,713.44 CPU
seconds. It has no separate input-only clock for these eight tasks.
Exploration, prior downloads and host prices are excluded. The archived
generation cost and end-to-end latency remain unknown.

### Reproduce

`python3 -B -m bench.verify_loops` checks the public digest, prior pools,
all budgets and nominations, both rounds of results, price-independent
timings and the separate grade offline. To regenerate use
[the pinned inputs and WASI setup](COLLECTIVE.md), Python 3.14.7,
Wasmtime 52.0.1 on PATH and three unused paths.

```sh
python3 -B -m bench.loop_repair search work/public.gz
python3 -B -m bench.loop_repair grade work/grade.gz --public work/public.gz
python3 -B -m bench.loop_checks work/extra.gz --public work/public.gz
python3 -B -m bench.verify_loops --public work/public.gz --grade work/grade.gz --extra work/extra.gz
```

[CLARA](https://www.microsoft.com/en-us/research/publication/automated-clustering-program-repair-introductory-programming-assignments/)
and [flexible control-flow alignment](https://arxiv.org/abs/2401.01416)
already use structural alignment in repair with correct examples. Here
a wrong implementation supplies a loop whose order of evaluation also
needs repair. The small grammar is a research instrument. General
transfer has yet to be established, so it stays outside the default CLI.
