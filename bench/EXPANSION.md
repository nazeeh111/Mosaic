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
