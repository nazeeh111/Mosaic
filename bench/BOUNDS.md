# How far can static patch composition go?

Diagnostic on the ten previously studied [historic issues](COHORT.md).
The original outcomes and the sizes of recurring edit vocabularies are
known. Freeze these comparisons before grading the new combinations.
Use every original eligible submission, with the same source and gate
pins. Give the competitors an oracle that can choose **any** passing
candidate from their finite sets. They can skip the public checks.

* **Three-way merge.** Try every unordered pair of distinct submitted
  trees with the common base. Accept a file straight away if only one
  side changed it or both sides agree. Otherwise run
  [Git merge-file](https://git-scm.com/docs/git-merge-file) in both
  orientations. Keep all clean results and reject a pair in an orientation
  if any file conflicts. Do not synthesize a conflict resolution.
* **Repeated edits.** Count support across distinct submitted patch
  byte strings. Give one vote to each original edit in each patch.
  An edit needs two votes. Try *every* nonoverlapping subset across
  the whole repository, with no file, scope, parse, compactness or
  representative filters. Run separately for whole-line replacements
  and for the production token / line decomposition. Take their union.
  This is an upper bound for those specific choices of atoms and
  support. [PatchFusion](https://arxiv.org/html/2607.01597v1) motivated
  the question. Its parser and canonicalization can differ. No
  implementation-level comparison with that system is claimed.

Measure every new tree on the same upstream gate. Reuse the published
input and base verdicts, cross-checking content and pool identity.
Also rerun the unchanged base and the upstream fix. Repeat successes in
fresh checkouts. Retain build errors, conflicts, rejections, zero-candidate
cases and indeterminate results. A timeout or harness error prevents
a negative bound. Given a finite set and a functioning deterministic gate,
a zero means that even a selector with the gate answers cannot solve that
case within the set. A different decomposition, test or class of programs
can change the result.

Count new accepted trees over completely failed pools separately from
issues with a passing individual. Report all additional measurements and
CPU / wall times. An oracle uses privileged information and has a
different cost structure from budgeted online search. It cannot serve
as a deployable selector.

## Confirmation amendment

On SymPy 14531, the first Git combination graded as passing, tree
`1e4e7816a89d2f54cd6392e887c1ac5c155796f23732b389358047ea62a0cf64`,
failed confirmation. The runner stopped, retaining the first observation
but losing the cause of the failed repeat. Treat that candidate as
indeterminate regardless of any subsequent passes. A failed confirmation
can reflect a test error, an unavailable result or a changing outcome.

Keep the first four completed cases. Rerun 14531 in a new directory and
compare the entire proposal set with the original sealed set. Repeat all
of its candidates in fresh checkouts and store each confirmation, including
errors. Continue with the remaining five cases. Any differing pair of
verdicts is indeterminate. A method needs two passing verdicts and no
previous confirmation failure for any combination it counts as a success.
An unresolved comparison cannot establish an impossibility bound.

## Results

All 84 eligible submissions from [the production replay](results/production.jsonl)
contributed, including duplicates. They represented 69 distinct trees
summed over the ten issues. Every ordered pair was considered. A new tree
differs from the original and all individual submissions. Recurring counts
are the union of the two decompositions. Gate seconds sum child process
durations, with repeats and both controls. CPU is child CPU time.

| Issue | Clean / conflicted orientations | New Git | New recurring | Confirmed Git | Uncertain | Gate s | CPU s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Django 14315 | 72 / 60 | 34 | 1 | 0 | 0 | 823 | 45 |
| SymPy 19783 | 62 / 28 | 31 | 1 | 12 | 0 | 3,107 | 154 |
| Django 10999 | 2 / 0 | 0 | 2 | 0 | 0 | 85 | 4 |
| Django 11206 | 18 / 72 | 9 | 0 | 0 | 0 | 249 | 14 |
| SymPy 14531 | 14 / 6 | 7 | 15 | 0 | 1 | 960 | 50 |
| SymPy 17139 | 0 / 6 | 0 | 2 | 0 | 0 | 224 | 11 |
| SymPy 17655 | 8 / 12 | 4 | 0 | 0 | 0 | 750 | 30 |
| Requests 1142 | 18 / 12 | 9 | 0 | 3 | 0 | 137 | 10 |
| Requests 1921 | 24 / 6 | 12 | 0 | 5 | 0 | 161 | 11 |
| Requests 5414 | 14 / 76 | 2 | 1 | 0 | 0 | 45 | 2 |
| **Total** | **232 / 278** | **108** | **22** | **20** | **1** | **6,541** | **331** |

See [all candidate hashes, charges and verdicts](results/bounds.jsonl).
There were 130 different new candidates, including 21 build failures.
None of the 22 recurring proposals passed. Generating all candidate sets
took 167.7 seconds. The graders made 172 calls on new trees and 20 on
controls. Five additional recorded checks from the interrupted run
cost 199.1 seconds and 9.1 CPU seconds. The interrupted confirmation,
its positive control and first planning time lack individual timings.
Original agent prices and generation times are unavailable.
All replays here used zero inference. Timing varied with heavy contention.

The first seven rows have no passing individual submission. **Git supplied
a confirmed recovery on one of these seven issues**, SymPy 19783.
Mosaic's production adaptive search recovered that issue and Django 14315
with six and five extra proposals respectively. Both were development
issues. No one recovered a confirmed new solution on the other five
fully failed pools here. Three Requests pools already contained passing
inputs, so eight further Git successes count only as alternatives.

A [post hoc comparison](results/merge-comparison.json) applied all twelve
accepted SymPy 19783 merges to the same [266 additional observations](challenge_cases.py).
Eight agreed throughout. Four disagreed on 31 observations apiece.
These 12 evaluations took another 753.7 seconds and 38.1 CPU seconds,
plus a reference run of 75.7 seconds and 3.3 CPU seconds.
A clean merge is a serious competitor whenever two outputs repair
different files. The uniquely positive separation here on Django 14315
does not establish a gain on unseen tasks.

### Reproduce

Use [the native environment and inputs](README.md#reproduce). Inspect
the submissions first. The original runner at `7a8b6d0` produced
the first four rows before the interruption. The amended runner can
execute all ten in a fresh data directory with the same source archives.
Run both commands after preparing the inputs.

```sh
python3 -B -m bench.bounds
python3 -B -m bench.merge_check
```

The confirmation amendment applies even if a new run sees matching
verdicts on the previously unstable tree. The first failed confirmation
and subsequent observed disagreement remain part of its evidence.

### Why the SymPy merge changed verdicts

The merged printer iterates the expression's set of free symbols.
The test expects the declaration of `x` before `y`. In a separate
[matched seed diagnostic](results/order-check.json), the merged printer
passed for seeds 0, 5 and 6. It failed for 1, 2, 3, 4 and 7. Every pass
had `x` first in the set iteration and the emitted code. Every failure
had `y` first in both. The upstream fix printed `x` first and passed on
all eight seeds. These 16 fresh processes took 531.9 seconds and 35.5
child CPU seconds. The result remains indeterminate in the original
comparison. The seed intervention demonstrates a reproducible failure.

Run `python3 -B -m bench.order_check` after preparing the historical inputs.
It uses the same Python 3.9 interpreter with user and site modules disabled.
The original isolated mode ignores `PYTHONHASHSEED`, so the diagnostic
sets the seed explicitly and puts only the test checkout and pinned
dependencies ahead of the interpreter's standard library.
