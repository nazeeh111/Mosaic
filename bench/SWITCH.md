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

## Results

**One condition was enough for all 106 accepted groups.** The second
condition added 19 programs at the group level, all rejected on extra
tests. This informed the decision to offer one condition in the CLI.
The result covers the one-call policy below, without measuring the
live CLI's behavior on multi-call tests.

| Provider pool and rule | Public fits | Accepted twice | Rejected | No fit | Distinct accepted programs | Functions |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Two workers, up to two conditions | 171 | 106 | 65 | 784 | 94 | 9 |
| Two workers, one condition | 152 | 106 | 46 | 803 | 94 | 9 |
| Two workers, basic conditions | 107 | 83 | 24 | 848 | 77 | 6 |
| Worker and simple fallback | 143 | 87 | 56 | 812 | 16 | 6 |
| Simple fallbacks only | 45 | 45 | 0 | 910 | 2 | 2 |
| Only the original workers, up to two conditions | 108 | 80 | 28 | 847 | 74 | 8 |
| [Earlier pairwise minimum or maximum](LATTICE.md#results) | 32 | 23 | 9 | 923 | — | — |

The winning one-condition programs used two original versions in 38
groups, one discarded proposal in 57 and two discarded proposals in
11. In 53 groups at least one chosen provider had raised an exception
on a public call. Moving the selection before the call let the program
avoid that exception. Across groups, including the discarded proposals
added 30 acceptances and lost four compared with originals alone under
the two-condition rule. It also changed the available evidence and
required those earlier searches.

The primary rule added 34 and lost 15 against a worker with a simple
fallback. Against the earlier pairwise result it added 101 and lost 18.
29 groups passed only under the primary rule when compared with the
union of the pairwise, worker-plus-fallback and simple-only controls.
Those three together passed 36 that the primary rule missed. A union
uses extra proposals and hindsight about which ones worked. It is an
opportunity count.

Two tasks explain all 45 simple-only results. On palindrome and
monotonicity problems, reversing or sorting an argument puts part of
the specification into the condition itself. In 31 other groups, all
on the same running-maximum task, even the original workers sufficed.
Every one of the nine functions had a passing public implementation
elsewhere in the archive. The accepted groups are new combinations
within the named groups. They do not establish nine previously unsolved
problems, 106 independent wins or general correctness.

| Function number | Groups | Primary fits | Passed twice |
| --- | ---: | ---: | ---: |
| 5 | 6 | 6 | 5 |
| 9 | 31 | 31 | 31 |
| 43 | 20 | 4 | 0 |
| 48 | 4 | 4 | 3 |
| 54 | 20 | 16 | 0 |
| 57 | 41 | 38 | 17 |
| 72 | 12 | 8 | 0 |
| 80 | 62 | 8 | 0 |
| 100 | 11 | 11 | 11 |
| 120 | 20 | 20 | 20 |
| 134 | 62 | 20 | 15 |
| 138 | 88 | 2 | 1 |
| 159 | 3 | 3 | 3 |
| Other 13 functions | 575 | 0 | 0 |

The [public choices](results/switch-search.json.gz) were
[committed before grading](https://github.com/nazeeh111/Mosaic/commit/668f7fc8a65729ba6fd473f21952b315c5c8fdf4).
The [two grades](results/switch-grade.json.gz) agreed for all 234
distinct programs across the policies. We measured 294 simple providers.
Public replay and planning took 389.48 elapsed seconds (31.40 CPU),
including 19.30 elapsed seconds (1.27 CPU) selecting programs. The
separate grade took 483.28 elapsed seconds (32.76 CPU). These are two
processes on a shared Apple silicon host. Wall times include interpreter
startup and writing, excluded from the inner clocks. The total of
872.76 seconds and 64.16 CPU seconds is incremental to [the earlier
work](LATTICE.md#measurement-costs), including 1,663.05 elapsed seconds
to reconstruct the discarded proposals. Sharing executions across
groups and strategies precludes a per-group deployment price.
No additional model calls were made. Original generation time, dollar
cost and a full end-to-end cost were unavailable.

## Reproduce

```sh
python3 -B -m bench.verify_switch
```

The [offline verifier](verify_switch.py) requires no worker code or
Mosaic import. It uses sets of example indices to reconstruct guard
partitions, compatible workers, tie breaks and selections from the
recorded facts and historical results.

For fresh execution first [reconstruct the old proposals](LATTICE.md#reproduce)
through the `bench.lattice_archive` command to create `$d/trials`.
Keep the same source cache, CPython 3.14.7 and Wasmtime 52.0.1.
At revision `668f7fc`, run the two stages in a fresh directory.
The last command can use the current verifier.

```sh
python3 -B -m bench.switch_study "$d/trials" "$d/branches"
python3 -B -m bench.switch_study "$d/trials" "$d/branches" \
  --public "$d/branches/switch-search.json.gz"
python3 -B -m bench.verify_switch --public "$d/branches/switch-search.json.gz" \
  --grade "$d/branches/switch-grade.json.gz"
```

## Transfer protocol on MBPP+

The [MBPP+ submission release](https://github.com/evalplus/evalplus/releases/tag/v0.2.0)
has 22 zero-temperature archives of 399 solutions each. Use the later
[378-task snapshot](https://github.com/evalplus/mbppplus_release/releases/tag/v0.2.0)
by task number. The archive, [input reader](mbpp_inputs.py), static
cohort digest and [execution plan](mbpp_study.py) are fixed before the
first evaluations on this collection. The new tasks can share programming
idioms and models with HumanEval. This is an evaluation of normalized
functions under an exact type-aware comparator. It is not an official
MBPP+ leaderboard result.

The first static reader admitted no programs because the archives also
contain top-level material such as a module docstring. We changed the
reader before any execution to require a single definition of the named
function, extract it alone and apply the same restricted syntax filter.
The filter accepts positional arity matches even if parameter names
differ. Omit tasks needing special [input conversions](https://github.com/evalplus/evalplus/blob/v0.3.1/evalplus/data/mbpp.py),
alternative [output rules](https://github.com/evalplus/evalplus/blob/v0.3.1/evalplus/eval/_special_oracle.py)
or nonzero tolerances. Require at least three distinct base inputs,
all base inputs supported, and at least twenty additional cases under
the existing size limits. Add the first eight extra cases in canonical
input digest order to the public set. Reserve the next 12 to 128.

The [byte pins](mbpp-sources.json) lead to 73 special exclusions, 107
reference or signature exclusions, 65 input exclusions and 13 tasks
with fewer than two distinct admitted programs. The remaining **120
tasks** include 589 distinct task and program pairs and 9,459 reserved
examples. Their combined data digest is
`9497a17a4a811a362715d3f57a27231b80318b0afb44962abc8c7f61877ca319`.
Do not expose the reserved outcomes until the public decisions are frozen.

For each task record the empty stub and every admitted original on
the public examples. Use one pool of **all public failures** per task
excluding the stub, provided the stub failed and at least two distinct
failed versions remain. There is no coverage screen. Report unavailable
pools and distinguish any task where none of the admitted originals
passed all checks. The primary comparison is a single condition against
the worker-plus-fallback control above on the complete failed pools.
Also try the two-condition, basic and simple-only rules. Separately
evaluate these five rules on all unordered pairs of distinct failures.

Give adaptive source search, structural composition, crossover with
mutation and local single-source transformations eight new trials each
on complete failed pools, using the problem number as seed. After an
adaptive miss, also test the single-condition rule with its compatible
discarded trials added. The latter result must include the search cost.
Grade every original public success and each distinct nominated public
success twice. Count successes, rejected nominations, pure misses,
total evaluations including repeats, time and any interruptions.
Do not claim equal compute or known generation prices. All submissions
execute under the [isolated runtime](collective_runtime.py) only.
No additional model calls are part of this experiment.

### Frozen public result on MBPP+

63 tasks had at least two distinct failed versions, with 446 failed
pairs. There were 16 tasks without any passing normalized submission.
The single-condition method nominated three programs on the 63 full
pools. The worker-plus-fallback control nominated seven. Each of the
four source searches nominated two. These are public fits only.

The [decision file](results/mbpp-public.json.gz) covers every task,
2,932 public queries on 2,275 distinct task and program pairs and
356 distinct nominations including original successes. The
[reconstructed source sizes](results/mbpp-sizes.json.gz) bind the
tie breaks. The offline check uses sets to enumerate both sides
of every eligible split. It reconstructs all the branch choices and
checks source search budgets, stored public verdicts and charges.
Regenerating the actual programs requires the archives.

```sh
python3 -B -m bench.verify_mbpp --before-grade
```

### Reserved results on MBPP+

**The comparison reversed.** In the 63 eligible tasks the two-worker
rule passed on one. A worker plus a simple fallback passed on five,
including the same one. The [precommitted decisions](https://github.com/nazeeh111/Mosaic/commit/11b685d8a9882640f53a0f131888be5b125525ac)
precede the [grade](results/mbpp-grade.json.gz). An independent
[implementation of the judge](collective_judge.py) reran every distinct
nominee twice on public and reserved inputs. The runs agreed throughout.

| Complete pool, one per task | Accepted | Rejected | No fit | Misses overall | Source trials |
| --- | ---: | ---: | ---: | ---: | ---: |
| Single condition | 1 | 2 | 60 | 62 | — |
| Basic conditions | 1 | 2 | 60 | 62 | — |
| Up to two conditions | 1 | 2 | 60 | 62 | — |
| Worker plus simple fallback | 5 | 2 | 56 | 58 | — |
| Two simple fallbacks | 3 | 1 | 59 | 60 | — |
| Adaptive edits | 2 | 0 | 61 | 61 | 242 |
| Structural composition | 2 | 0 | 61 | 61 | 254 |
| Crossover and mutation | 2 | 0 | 61 | 61 | 239 |
| Local transformations | 1 | 1 | 61 | 62 | 492 |
| Adaptive, then a single condition | 3 | 2 | 58 | 60 | 242 |

The final row reuses the adaptive search. Its branch stage applied
only on the 61 misses and added one acceptance and two rejections.
The source trial column counts new source search proposals. It excludes
provider evaluations, repetitions and rendered branches. The search
also ran 11 to 13 simple providers per eligible task. Those tests are
part of the shared query count.

| Overlapping pairs within tasks | Accepted | Rejected | No fit | Distinct tasks solved |
| --- | ---: | ---: | ---: | ---: |
| Single condition | 3 | 6 | 437 | 1 |
| Basic conditions | 3 | 5 | 438 | 1 |
| Up to two conditions | 3 | 6 | 437 | 1 |
| Worker plus simple fallback | 23 | 15 | 408 | 5 |
| Two simple fallbacks | 5 | 6 | 435 | 3 |

The 446 pairs supply repeated observations on the same tasks. They
are especially sensitive to tasks with many failures. Neither table
supports an overall winning strategy. Of 323 admitted original public
passes, 317 passed the full grade on 103 of 120 tasks. **No rule here
solved any of the 15 eligible tasks with no fully passing original.**
All accepted generated sources differed from every admitted original
for their task. Source identity and task-level novelty are different.

[Coverage](OFFSETS.md) limits recovery. Just five of 63 pools contained
a correct output for every public input across their members. Fourteen
pools missed one input and another ten missed two or three. Adding simple
providers raised coverage to 17 pools. This may help explain why the
result changed relative to a screen selected for complementary workers.

**Costs.** Across the complete panel the public and grade stages used
2,932 and 712 program evaluations respectively. These include 356
nominees graded twice. Total measured time was 4,321.76 seconds
elapsed and 234.39 seconds of CPU on a shared host. The public command
used 1,476.55 and 87.99 seconds, grading 2,845.21 and 146.40. The
receipts retain inner clocks, setup and query counts. No interrupted
stage was resumed. Download, exploratory static filtering, offline
verification and prior agent generation are outside these times.
Historical generation prices and end-to-end cost are unknown. Recovery
and grading made no model calls. This is a local replication using a
separate judge. There has been no external replication of these results.

### Repeat the MBPP+ study

Run `python3 -B -m bench.verify_mbpp` offline. `--details` lists results
by task. It checks pinned file digests, rederives the decisions from
the public observations and source lengths, and counts both repetitions
and all misses. The reports matched under Python 3.11 and 3.14.

For a fresh run, prepare [the pinned runtime](COLLECTIVE.md#reproduce)
with `python3 -B -m bench.collective_data --fetch`. This also downloads
HumanEval inputs that the transfer run does not use. Keep Wasmtime
52.0.1 on PATH and use CPython 3.14.7. The solver and roster were
frozen at `71988b5`. The commands below also work at `bcc129a`, which
contains the same pinned sources and the verifier. Use an empty path
for `out`. Keep input material outside version control.

```sh
out=work/mbpp-replication
python3 -B -m bench.mbpp_inputs work/mbpp-inputs --fetch
python3 -B -m bench.mbpp_study work/mbpp-inputs "$out"
python3 -B -m bench.verify_mbpp --before-grade --rebuild work/mbpp-inputs \
  --public "$out/mbpp-public.json.gz" --sizes "$out/mbpp-sizes.json.gz"
python3 -B -m bench.mbpp_study work/mbpp-inputs "$out" \
  --public "$out/mbpp-public.json.gz"
python3 -B -m bench.verify_mbpp --public "$out/mbpp-public.json.gz" \
  --sizes "$out/mbpp-sizes.json.gz" --grade "$out/mbpp-grade.json.gz"
```

## Installed CLI replay

We revisited [the arithmetic example](LATTICE.md#installed-cli-replay)
after inspecting the archive grades. We used the same two reviewed
normalized submissions. Each unittest now calls the function indirectly
and checks conservation, bounds and whether either the supply or request
is exhausted. There is no explicit answer table for the planner.

After testing the base, two inputs and two unsuccessful source
combinations, `mosaic rescue --source-errors --by-call` considered 15
distinct call partitions and 20 ordered pairs of providers for each.
The [independent count](verify_switch_cli.py) rules out 298 of those
300 choices using the recorded failures. Two choices remain, differing
in which body handles equality. The first tested branch uses the
discarded trial when the requested amount is smaller than the supply.
Otherwise it uses an original submission. It passed all 18 checks twice.

The initial rendering used 721 bytes. After sharing common statements
and checking both projections, the [rerun](results/switch-native.json)
used 322 bytes. The harness applied the patch through Git, repeated
128 further examples and checked all 262,144 triples of quantities
between 0 and 63 inclusive, twice. All passed. The installed CLI replay
cost 70.53 elapsed seconds and 5.39 CPU seconds including setup and
additional tests, with 16 test processes including discovery and
profiling. The initial run took 58.33 and 5.49 seconds respectively.
Neither made a model call. This was a selected demo. Both programs
were developed and checked on the same task.

Run `python3 -B -m bench.verify_switch_cli` offline. After installing the
current CLI and preparing the [pinned archive](LATTICE.md#reproduce),
use `python3 -B -m bench.switch_cli work/branch-example` to execute it
again. This one [driver](switch_cli.py) runs locally with the two
reviewed arithmetic submissions pinned by digest. The larger collection
is restricted to the isolated guest.

Append `--certify` to run a second, separately charged comparison before
applying the patch. It checks the same reserve and grid against the
base and each distinct input once, then the generated program twice.
In a follow-up on the saved state, that gate rejected the
base and both inputs and accepted both confirmations. The five test
processes took 17.88 seconds in total, 22.87 seconds elapsed including
replay. The original recovery costs above exclude this follow-up. This
checks the result against the controls on previously used examples.
