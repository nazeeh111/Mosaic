# Prospective replay with more independent attempts

The target is the incremental value of an additional pool of agents. Freeze
the engine at [06993f7](https://github.com/nazeeh111/Mosaic/tree/06993f75a459dbe846e459e3b2feec114bdc83fa).
Keep every assigned issue. Do not replace issues with no usable inputs,
broken calibration, timeouts or unsuccessful searches.

| Case | Editable files relative to django/ or sympy/ |
| --- | --- |
| django__django-12262 | template/library.py, template/base.py |
| django__django-14534 | forms/boundfield.py, forms/widgets.py |
| django__django-15103 | utils/html.py, template/defaultfilters.py |
| django__django-16429 | utils/timesince.py, utils/timezone.py |
| django__django-16667 | forms/widgets.py, forms/fields.py |
| sympy__sympy-13091 | core/basic.py, core/expr.py, core/numbers.py |
| sympy__sympy-15809 | functions/elementary/miscellaneous.py, core/operations.py |
| sympy__sympy-20438 | sets/sets.py, sets/handlers/issubset.py, sets/handlers/comparison.py, core/relational.py |

These are purposively chosen from two projects already set up for native
tests, using test counts and 2024 failure path frequencies. The problem
statements are public, sometimes with explicit fix suggestions. File scope
also uses those statements. This is a prospective analysis of historical
data. The issues may be familiar to a model. No March 2025 pool, candidate
implementation for these cases, upstream solution or new test body was
reviewed to design this experiment.

1. Use the original 17 archives from [the historical cohort](COHORT.md)
   and separately the same pool expanded with every `2025*` Verified
   directory with both `all_preds.jsonl` and `results/results.json` at
   [the March snapshot](https://github.com/SWE-bench/experiments/tree/36fefa92203cf01b62b8d2e1e4c596686c9ae7a5/evaluation/verified).
   That adds 13 archives. Apply the same source and outcome filters,
   including the whole-patch rule. Report reasons and duplicates.
2. Freeze issue probes using only the problem statement and original
   checkout before reading any proposed changes or upstream tests. Derive
   a second contract from upstream tests. Retain adjacent regression tests
   where supported. The unchanged base must fail both and the upstream
   implementation must pass both. Record any exclusions and setup repairs.
3. Review eligible inputs before execution. Compare adaptive in both
   populations. On the larger pool also run paired, additive, greedy, whole,
   random, frozen, consensus and evolve. Use seed 378, the entire eligible
   pool and a maximum of 12 extra distinct trees per method, including
   deletion reduction. Charge methods fully for shared observations.
   Preserve measured CPU, check and planning time. Report original prices
   and generation latency as missing where unavailable.
4. Seal all ten decisions per issue before grading any submitted or proposed
   source. Use Git to verify exported repairs in fresh checkouts twice.
   Report primary paired gains and losses in accepted outcomes on the eight
   assigned cases and the number of independently accepted reconstructions
   over entirely failed pools. A reconstruction must differ from every
   input. Selection of an already passing input is a separate endpoint.
   Retain all misses, false proposals and indeterminate results. Additional
   checks or budget changes after disclosure are exploratory.

Small denominators and purposive selection limit all comparisons. These
are local native tests under pinned Python dependencies. They do not
measure an official leaderboard score.

## Issue checks frozen before inspecting the submissions

The first user message in the [September archive](https://github.com/SWE-bench/20260901_mini-v2.4.2_gemini-3-5-flash/tree/2f6637a2557da1f7b5f2b583ab7090a077bbeed2/trajs)
supplied each description. The statement digest covers the trimmed text
inside the PR description tags including its one-line introduction.
The eight base checkouts failed the following [public contracts](expansion_checks.py).

| Case | Base checks passed |
| --- | --- |
| 12262 | 3/7 |
| 14534 | 2/6 |
| 15103 | 2/6 |
| 16429 | 3/7 |
| 16667 | 3/8 |
| 13091 | 3/6 |
| 15809 | 3/6 |
| 20438 | 2/6 |

## Calibration and replay

One published prediction file used a JSON array in a file named
`all_preds.jsonl`. Decode its array as rows with the same duplicate
and eligibility rules. Two upstream suites needed their own Django
test apps registered to load bundled templates. The initial missing
fixtures were `inclusion.html` (12262) and
`forms_tests/use_fieldset.html` (16667). Recalibrate both without changing
any issue checks. The SymPy 13091 upstream fix passed the three upstream
tests and failed the frozen reflected inequality example. Preserve that
failed calibration. Its reference patch also spans files outside the
editable set. No failed inputs were available for Django 16429.

Use the [native environment](README.md) and interpreter variables.
The first two commands only prepare files. Inspect the downloaded patches
and upstream fixtures before any execution. The last command rederives
verdicts, proposal charges and timings from the stored measurements.

```sh
python3 -B -m bench.deps
python3 -B -m bench.expand fetch
python3 -B -m bench.native 12262 14534 15103 16429 16667 13091 15809 20438
python3 -B -m bench.expand run
python3 -B -m bench.expand evidence
```

The review directory includes potentially eligible patches before Git
application. Application failures are recorded and never run. The
expanded pool shares a cache of content-addressed measurements with
the smaller pool. Each policy is charged for every distinct query
it would make alone. Both populations seal their decisions before
the runner begins independent input checks.

## Results on all eight assignments

The default adaptive strategy gained **zero** independently passing
answers from 13 more sources. It lost zero. It ran more checks, and its
summed search and grading time grew from 5,104 to 6,080 seconds.
Two other methods recovered solutions on different issues. This is a
failure for the primary hypothesis. A selector that can tell which
method succeeded by looking at the independent tests would have an
unfair advantage.

The [records](results/expansion.jsonl) include all 240 issue–source
pairs and decisions. Of these, 104 qualified, 79 had already been
reported successful, 40 changed files outside the contract, six failed
Git application, six were missing or invalid, and five exceeded the
size bound. The 104 submissions gave 78 distinct source trees across
seven issues, including the 14 trees in the failed calibration.

| Issue | Eligible | Unique early → expanded | Upstream tests | Outcome |
| --- | ---: | ---: | ---: | --- |
| Django 12262 | 10 | 9 → 10 | 22 | Additive and consensus found the same repair. Early adaptive nominated a rejected tree. |
| Django 14534 | 21 | 9 → 10 | 26 | Selected inputs failed the independent suite. |
| Django 15103 | 7 | 4 → 7 | 4 | No search recovered a passing patch. |
| Django 16429 | 0 | 0 → 0 | — | No inputs. |
| Django 16667 | 19 | 9 → 11 | 26 | Selected inputs failed the independent suite. |
| SymPy 13091 | 21 | Unscored → 14 | 3 | The upstream fix failed one issue check. |
| SymPy 15809 | 8 | 7 → 8 | 2 | Crossover and mutation recovered a patch on its twelfth proposal. |
| SymPy 20438 | 18 | 12 → 18 | 5 | Selected inputs failed the independent suite. |

All 64 distinct inputs on the six scored issues failed the independent
tests. All ten strategies include each of those six issues. A rejection
means a public pass failed independent grading. A miss means no public
pass. The time columns sum recorded charges across the six issues. Search
includes planning. Grade includes the base, inputs and each nominated
tree plus a repeat after acceptance. CPU measures child processes.
Machine load made elapsed times much larger than CPU. Each strategy made
zero additional model calls. Historical inference prices and generation
times are unavailable, so the end-to-end dollar totals are unknown.

| Strategy | New | Rejected | Miss | Proposals | Probe / grade calls | Search s | Grade s | CPU s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Adaptive, early | 0 | 4 | 2 | 36 | 92 / 57 | 3,114 | 1,990 | 264 |
| Adaptive, expanded | 0 | 3 | 3 | 36 | 106 / 70 | 3,596 | 2,483 | 318 |
| Paired | 0 | 3 | 3 | 36 | 106 / 70 | 3,612 | 2,483 | 319 |
| Additive | 1 | 3 | 2 | 31 | 101 / 72 | 3,619 | 2,538 | 316 |
| Greedy | 0 | 4 | 2 | 35 | 105 / 71 | 3,609 | 2,509 | 318 |
| Whole | 0 | 3 | 3 | 26 | 96 / 70 | 3,289 | 2,483 | 301 |
| Random | 0 | 3 | 3 | 36 | 106 / 70 | 3,605 | 2,483 | 318 |
| Frozen | 0 | 4 | 2 | 32 | 102 / 71 | 3,524 | 2,509 | 315 |
| Consensus | 1 | 3 | 2 | 3 | 73 / 72 | 2,600 | 2,538 | 267 |
| Crossover and mutation | 1 | 3 | 2 | 36 | 106 / 72 | 3,485 | 2,623 | 321 |

Django 12262 needed a single replacement. It was present inside three
independently failing patches. Consensus nominated it immediately,
while additive needed six proposals plus one reduction check. SymPy
15809 combined two wrong branches and two documentation edits. Its
second branch checks Min a second time. Max falls through to an existing
identity rule. The upstream pass is genuine, but redundant code makes
this a poor patch to ship without review. The count of edits with
different origins alone cannot establish that all contributors were
necessary.

### Interpreter amendment and evidence

The [controls and interrupted attempt](results/expansion-controls.json)
include two unsuccessful template setups and a separate grading failure.
On 20438, Python 3.9 stopped in a recursive input after nine grades.
A new directory preserved both sealed decisions byte for byte and all
19 public measurements. Only the independent checker changed, to Python
3.11 with a recursion limit of 256 for this issue. Both controls were
rechecked. All nine existing grades agreed on pass status, test count and
failures on replay. All 19 trees were then scored, including the one that
triggered the interruption. The nine retained original grades cost 566.2
additional seconds and 27.0 CPU seconds. The interrupted process time
was unavailable. No initial grade was used to change a choice.

The original replay used [4b234b1](https://github.com/nazeeh111/Mosaic/tree/4b234b1).
For 20438 apply the interpreter amendment in `native.py` and `oracle.py`
before calibration. Setting `--jobs 1` runs one issue at a time. Published
records use the original seven directories plus the amended 20438
directory. The [evidence reader](evidence.py) checks the submitted trees,
pre-grading decisions, budget, gate receipts and exact accepted bytes.

### Follow-up on edit necessity and test coverage

[The larger checks](expanded_edges.py) were designed after the two
successes. These use no agent calls, and none of their results enter
the original search. [The intervention record](results/expanded-challenge.json)
gives every edit mask, patch digest, disagreement count, gate and timing.

* **Django 12262.** The accepted patch matched the upstream implementation
  on 2,496 combinations of positional, named and repeated arguments.
  The original checkout differed on 606. The rejected early proposal
  also agreed on every combination. The grid always supplied a mapping
  of keyword defaults. The original tests exercised an omitted mapping
  and raised four errors in that proposal. A large grid can miss a
  single important state.
* **SymPy 15809.** Removing both docstring edits kept both upstream tests
  green. Restoring the individual branch from either of the two code
  donors failed at least one test. With just documentation, both empty
  inputs and their compositions still failed. Two different coding
  agents contributed to the surviving program change. The third source
  supplied only documentation. These interventions establish local
  necessity within this construction. A different patch could solve
  the issue with fewer sources.
* **Changing outcomes.** Across 996 observations, the two initial
  reference runs agreed, but the accepted SymPy version disagreed on
  six nonempty pairs. The same code without its docstrings disagreed
  on zero. The [seed diagnostic](results/seed-check.json) reran both
  the upstream and recovered versions under six matched interpreter
  hash seeds. Every matched pair of executions agreed on all 996
  observations. Comparing each upstream run to upstream seed zero
  produced 0, 8, 6, 6, 4 and 6 differences. Some differences concern
  actual returned values in subclasses. The first discrepancy remains
  in the record. This check found no additional discrepancy attributable
  to the patch under matched seeds. It took 770.5 seconds and 36.8 CPU
  seconds across twelve processes.

After the original expanded trials, run `python3 -B -m bench.expanded_challenge`.
The six-seed diagnostic, `python3 -B -m bench.seed_check`, reads that run's
checked identity, the sealed answer and the original archive. It disables
site modules and permits the explicit seed as in the [merge test](BOUNDS.md).
