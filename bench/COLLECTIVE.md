# Can one failed implementation supply a missing operation to another?

Use the [released model programs](https://github.com/evalplus/evalplus/releases/tag/v0.1.0)
from [EvalPlus](https://arxiv.org/abs/2305.01210). A function can return
the right result for an edge case even when its main algorithm is wrong.
Try that guard on a better implementation. Also test normalizations and
strict comparisons when no input ever solved a particular check.

These are archived code generation samples. They do not include agent
trajectories, tool calls, inference latency or prices. Count these trials
separately from repository repairs and the controlled fault experiments.
This comparison uses its own data filter, contract and scoring method.
It is unsuitable as a HumanEval+ leaderboard score.

## Frozen population

Use all 31 greedy sample archives and
[HumanEval+ v0.1.10](https://github.com/evalplus/humanevalplus_release/releases/tag/v0.1.10).
The [pins](collective.json) and [reader](collective_data.py) fix the inputs.
Keep raw samples, reference implementations, examples and generated
programs out of the public evidence.

* Check all 5,084 entries as data. Take one top-level function with
  the expected parameters. Remove annotations, docstrings and module
  imports. Use Python 3.14 to normalize the syntax. Exclude free names
  outside the listed builtins, unsupported method calls, imports inside
  the body, unbounded loops and the other constructs in the reader.
  Deduplicate normalized texts and keep all contributing model IDs.
* The reference must meet the same filter and have zero tolerance.
  For inputs, keep small integers, short ASCII strings and short lists
  of small integers. Require all distinct base examples, at least three,
  and at least 36 distinct eligible extra examples absent from the base.
  Require two or more distinct eligible submissions.
* Of 164 tasks, 77 fell outside the reference filter and 19 more outside
  the input filter. The remaining 68 have at least two distinct programs.
  The normalized roster and examples have digest
  `e7be580aadd8b1098620b88c770e69afc6e413de3f171fd4cde85da33548a07f`.
* Order extra inputs by the SHA-256 of their compact JSON. Use the base
  examples and first 12 extras for public checks. Reserve up to the next
  128 for a separate grade. Use reference answers and require the right
  outer return type. Compare sequence elements and dictionary values
  recursively. Dictionary keys and set members use Python equality. The task measures return values. It does not check all
  side effects, performance or equivalence outside these inputs.

Use task numbers divisible by four for development (20 tasks). Freeze
the algorithms and protocol before running recovery on the other 48.
This split withholds outcomes. The public task names and source data
were available during the design.

## Three questions and denominators

1. **Do whole teams benefit?** Sort the 31 model IDs by the digest of
   the JSON array containing `team-v1` and the ID. Deal them in turn to
   four teams A to D. Keep these memberships across all problems. Report
   how many teams have any public pass, how many have too few distinct
   inputs, and how many can be rescued. This is the primary comparison.
2. **What can a collection of failures yield?** Pool every distinct
   eligible program that fails a public check on the task. Other models
   can have public successes on the same task. Flag any solution already
   present in the entire eligible archive.
3. **How often do two versions suffice?** Try every unordered pair of
   distinct eligible implementations. This additional comparison was
   prompted by frequent passing inputs on the development teams. Count
   each text pair once. Pairs on the same task share tests and programs.
   Report the number of tasks behind the wins and losses too.

In each panel, start from an empty implementation with a matching
signature and a `pass` body. Give any public success to selection.
Otherwise require two distinct non-base implementations. Never remove
a passing member of an intact team or pair. A solution in one panel
cannot teach another panel how to solve the task.

## Comparisons and cost

[Search](collective.py) calls Mosaic's solver on a one-file task with
eight extra distinct programs per eligible pool. Stop at the first
complete public pass. Test whole combinations, consensus, greedy,
crossover with mutation, additive, paired, adaptive, adaptive with
`--propagate` and adaptive with `--compose`. Add two challengers.

* [Rebase](rebase.py) can choose any initial program as a merge base.
* Local tries one-donor edits on the best two programs, alternating
  between them. Try strictness changes, strip, lowercase, sorting,
  a zero guard, absolute value and a falsey guard. This directly tests
  whether a second program is needed to nominate a repair.

Only the public check masks guide search. Repeat the selected program
or closest witness in every eligible pool. Keep negative trials, program
errors, scope, timing and source identities. Each method starts a
separate WebAssembly guest, measures the originals once per task and
shares those initial observations across its overlapping groups.
Remeasure proposals even when another group saw the same bytes. Record
the complete method wall time and process CPU including the child.
Charge data preparation and compilation separately. Count only recovery
model calls as zero. Original generation time and cost remain unknown.

Seal the public decisions before the separate grade. Reconstruct the
nominated programs from the pins. Grade the base, all admitted originals
and every distinct public nomination in fresh guests. Repeat the grade.
A recovery must differ from its inputs, pass public checks and pass both
fresh grades. Report rejections, unknowns and paired wins and losses.
There is no retry using a withheld failure.

## Reproduce

Use CPython 3.14, a trusted Wasmtime command on PATH and an isolated
POSIX environment. The measured host used Wasmtime 52.0.1. The first
command downloads public assets and checks their digests. The second
compiles a pinned CPython guest locally and runs submitted programs.
Use a fresh output directory for each invocation.

```sh
python3 -B -m bench.collective_data --fetch
python3 -B -m bench.collective development work/teams-dev
python3 -B -m bench.collective transfer work/teams-transfer
```

The [runner](collective_runtime.py) passes JSON over pipes. Its guest
receives the Python standard library, an empty environment and no
network capability. It has a 128 MiB memory limit, a fuel budget of 50 trillion Wasmtime
units for the whole guest session and a 30-minute timeout per reply.
A guest failure stops the experiment. Never supply a precompiled Wasm
cache from another party. Use [independent isolation](../SECURITY.md)
for untrusted code.

## Development decisions before grading

The 20 development tasks yielded 21 eligible team attempts, 19 collections
of public failures and 840 pairs. No method found a public pass on an
eligible intact team. Composition nominated four answers on the
collections, compared with two for local edits and one for rebasing.
It nominated ten on the pairs and local edits nominated twelve. These
are public outcomes. The development choices were informed by inspecting
partial solutions, a prototype test on three nominations and the group
counts. All three prototype nominations passed their reserved examples
twice, and the full archives contained other public successes for each
of those tasks. In another task an operator transfer matched an archive
entry outside the group.

That first comparison used `c080946` for the composer. A separate
review then found that an exception name, import alias or pattern
capture could hide a parameter. The guards also needed to respect
local names and comprehension scope, and very large hexadecimal
constants could interrupt comparison. The corrected version at
`9e34cef` uses Python's symbol tables and limits integer bounds to
128 bits. Repeat the full development comparison after these changes.
Keep the corrected version fixed for transfer.

Pack each completed trial before the new grade. The packed record
contains code hashes, test outcomes, decisions, timing and model IDs.
It contains no executable submissions, answers or example values.

```sh
python3 -B -m bench.collective_pack work/teams-dev work/dev-public.json.gz
python3 -B -m bench.collective_grade work/dev-public.json.gz work/dev-grade.json.gz
python3 -B -m bench.verify_collective work/dev-public.json.gz work/dev-grade.json.gz
```

The grader regenerates all proposals, including misses, from public
observations. A separate comparison function rechecks every original
and public nomination on the complete public and reserved examples
in two new guests per task. This is an independently implemented
check on the same host. The reference implementation is shared.

## Corrected development results

The [sealed choices](results/collective-development-public.json.gz)
and [fresh observations](results/collective-development-grade.json.gz)
cover 20 tasks. The revised scope checks changed the set of programs
tried on eight. The number of public passes stayed the same. An
independent scoring function regenerated all 3,646 program identities
and checked 288 original, base or proposed programs twice, with
81,772 example comparisons in all. Every public nomination passed both
grades. All candidates are from the archived submissions and mechanical
transformations of them. These are development outcomes.

| Method | Intact teams, 21 | Failed subsets, 19 | Pairs, 840 | Proposals | Wall s | CPU s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Whole combinations | 0 | 0 | 0 | 0 | 55.79 | 3.18 |
| Consensus | 0 | 0 | 0 | 0 | 54.14 | 3.20 |
| Greedy | 0 | 0 | 4 | 1,629 | 61.05 | 4.38 |
| Crossover | 0 | 0 | 2 | 1,633 | 63.80 | 4.66 |
| Additive | 0 | 0 | 4 | 1,629 | 71.75 | 4.74 |
| Paired | 0 | 0 | 4 | 1,629 | 69.21 | 4.94 |
| Adaptive | 0 | 0 | 2 | 1,638 | 89.26 | 6.45 |
| Propagation | 0 | 0 | 1 | 2,431 | 115.86 | 8.05 |
| Rebase | 0 | 1 | 0 | 199 | 30.16 | 2.02 |
| Local edits | 0 | 2 | 12 | 6,950 | 93.79 | 6.40 |
| Composition | 0 | 4 | 10 | 2,205 | 130.29 | 8.62 |

Of 80 intact teams, 56 already had a public pass and three had too few
distinct failures. All 21 eligible searches missed. On failed subsets,
composition missed 15 times. One of its four solutions matched bytes
from a program outside that subset. On pairs it missed 830 times and
six successes matched another archived program. Local edits gained seven
pairs relative to composition and lost five, with nine matches elsewhere
in the archive. Its twelve accepted pairs came from two tasks. Composition's
ten came from four. In every solved group some other program in the full
archive passed both the public and reserved inputs. The comparison
measures recovery for a particular group. It provides no evidence of a
previously unsolved task across the whole model collection.

The eleven methods include fresh public replays of best witnesses.
Propagation produced 273 invalid proposals, included in its total.
The search used 993.08 seconds of wall time and 68.76 CPU seconds,
including 147.00 and 11.75 for setup. Reconstruction and grading took
1,320.94 seconds of wall time and 59.91 CPU seconds. The total for the
corrected search and grade was 2,314.02 wall seconds and 128.67 CPU
seconds on a busy host. The earlier development search with the
superseded rules took 908.39 wall seconds and 65.43 CPU seconds. An
interruption before the first completed grade produced no receipts
and its duration is unknown. These numbers exclude that interruption,
earlier prototyping, downloads and original model inference.

Run the offline checks with

```sh
python3 -B -m bench.verify_collective \
  bench/results/collective-development-public.json.gz \
  bench/results/collective-development-grade.json.gz
```

The reader rederives group membership from the task and owner pins,
validates the budget and recorded observations, checks repeated grades
and rejects per-method times shorter than the trials inside them.
It cannot verify a wall clock independently or reconstruct source text
from hashes. Use the grader with the pinned inputs for source replay.

## What can overlapping teams share?

On the corrected development panel, play back all eleven searches from
scratch. The [shared runner](collective_shared.py) keeps one public
measurement per exact program text in one problem. It also shares edit
decomposition for the same ordered inputs and expansion flags. Every
search still ranks its own proposals using only its own observations.
The earlier decisions are used to check the finished replay.

The [replay record](results/collective-development-shared.json.gz) matches
all 20 decision tables after removing clocks. These include failed
proposals, outcomes, named owners, tie choices, enumeration scope and
composition origins. The cold run requested 3,091 input evaluations,
19,943 proposals and 9,680 checks of selected answers and witnesses.
Of these 32,714 requests, 3,646 had distinct program text within a
problem. A separate guest reran the 365 distinct selections, including
354 failing witnesses. Every check matched. In all, 4,011 executions
replaced 32,714, a reduction of 87.7%.

| Development replay | Wall seconds | CPU seconds |
| --- | ---: | ---: |
| Original separate searches | 993.08 | 68.76 |
| Shared measurements only, exploratory | 664.42 | 39.72 |
| Shared measurements and edit analysis | 608.64 | 32.76 |

Times include preparation, guest compilation and the public replay.
They exclude the final offline comparison, writing the result, reserved
grading and model generation. The last replay including final comparison,
write and interpreter startup took 616.36 wall and 33.17 CPU seconds.
These were single runs on a busy host. The savings in executions cannot
be read as an equivalent speedup. The 3,281 unselected programs had no
second execution in the shared run. A repeated failure could change on
another execution. This optimization assumes deterministic, isolated
function checks. It does not change ordinary recovery or certification.

Verify the recorded decisions and recheck digests offline with

```sh
python3 -B -m bench.collective_shared \
  bench/results/collective-development-public.json.gz \
  bench/results/collective-development-shared.json.gz --verify
```

For a live replay, use a new output path and omit `--verify`. Follow
the guest setup instructions above. The offline command checks the
record for consistency. Only the live command executes the programs.

## Resource correction before finishing transfer

The original resource allowance stopped the first transfer attempt
while evaluating the inputs on task 139. At that point 41 of 48 tasks
in the whole-combinations baseline had run. No completed method was
saved. The failed attempt took 375.24 wall seconds and 25.02 CPU
seconds. A separate attempt on task 139 reproduced the stop. With
the larger allowance, tasks 139 and 147 both completed their original
program checks. Keep the algorithms, examples, groups, budgets and
grade unchanged from `b3c4c0b`. The retry records each completed
method and task separately so an interruption cannot erase an
already completed task. Independent method runs can overlap. Add
their elapsed times as work charged to the comparison and report
elapsed calendar time separately.
