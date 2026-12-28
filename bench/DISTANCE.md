# Can a failure report progress on an unseen behavior?

A public test can reject every observed program, even when one proposal
produces a result much closer to the goal. Give an optional distance to a
failed check. A repair still has to pass all the actual tests.

The [ranking](../mosaic/distance.py) compares programs that differ
at just one edit. Start near the best program by passing checks, breaking
ties with the sum of remaining distances and then edit count and mask.
For each possible move, sum the measured reductions in distance across
matched pairs. Limit the benefit on each check to the amount the current
program still lacks. Charge every increase in full. Rank by the difference
between benefit and damage divided by their sum. With no change or no
comparison, use zero. Break ties by the average net benefit per comparison
and then fewer edits and mask. Measure one neighbor and repeat. The
comparison is a guess about a new context. A bad hint can waste the
entire search budget.

## Evaluation before transfer

The prior [controlled study](EXPERIENCE.md) used different faults on
the same function to teach preferences. Test two ways of transferring
information without matching exact lines.

1. Apply the same distance rule to new code. A deterministic test supplies
   distances. Exact answers score zero. Errors and type mismatches have
   maximal distance. Scale absolute numeric differences by one plus the
   magnitudes of the two numbers. Use differences in days for dates.
   For strings compare matching characters and shared character counts.
   For sequences average component differences, charging the maximum
   for each absent item. Convert the result to an integer from 0 to
   10,000. The [study driver](distance_study.py) fixes the details.
2. Learn whether edits that a worker keeps, abandons or shares with
   other workers tend to improve checks. Count each worker once per
   observed edit. On unresolved jobs, reward an edit when switching
   it on gains some checks and loses none across all single-edit
   comparisons. Penalize the reverse. Keep one training job per distinct
   source. Count both exact numbers of workers and the coarser pattern
   of whether anyone retained or discarded the edit. The table contains
   no file names or source text. Never use a private grade for learning.

Develop on 56 draws each for the calendar, help and range-formatting
functions. The exploratory screens varied tie breaking, aggregation,
weight and the use of a whole combination before a single change. The
retention approaches have been close to simpler rules. On 158 pools with
no public success, one preliminary distance ranking recovered a public
pass on 81 compared with 78 using the same tie breaker with pass counts
for the move but still distances for the starting point. These counts
helped design the method. They are outside the transfer assessment.

Freeze both rules, the training schedule and all methods before running
the transfer panel. Keep every draw from seeds 27800 through 27823 on
the nine other [pinned functions](kernels.json). No code from these
functions enters training. They are known from previous evaluations,
and the new draws can repeat an older fault. Report distinct sources.
Some functions share one repository. These are artificial faults and
deterministic programs performing local repair, without language models.

* Use four workers pursuing 12 of 48 public examples each. Keep all
  intermediate and terminal edits. Replay complete inputs and at most
  eight additional distinct programs per method. Stop at first public
  success. Make all decisions on an episode before using the other
  64 examples. A new success must pass both sets, differ from every
  input, and have no passing individual in the pool. Report cases with
  a passing input, unknown outcomes, misses, regressions and exact
  restorations separately.
* Compare with selection, compatible unions, recurring edits, greedy
  search, crossover with mutation, seeded random search, additive,
  paired, frozen and adaptive. Compare the distance rule with the
  same method using binary distances and with a hill climber that
  orders parents by passed tests and summed distances and attempts
  the first available single change.
* For the retention comparison try the inferred directional changes
  together, otherwise take the best available single step from a
  high-scoring program. Compare the direct rule (net proportional
  effect and one quarter of the relative difference in best scores)
  against voting by worker retention and the learned table. Weight
  these latter adjustments by 0.4. Divide learned vote margins by
  the number of votes plus four, averaging coarse and exact scores.
* Charge generation, search, failed checks, calibration and independent
  evaluation to every method using those observations. Include training
  in the learned method, and show common setup separately. Use wall
  and process CPU seconds. Record zero inference calls and prices for
  these deterministic workers. Do not infer a commercial cost ranking.
  Require independent reconstruction of every proposed source and test
  verdict before relying on the totals. Keep the default Boolean
  workflow unchanged.

## Installed command check after observing the study

We selected two improvements where the restored file needs several
workers' edits. For More Itertools batches use 27815 (the assistance of
three workers is required by the recorded operations). For Humanize use
27819, the only win against the default on that function with no one
worker able to supply all the required edits. Include the first reverse
result from dateutil, 27805. The selection is deliberate. This is an
integration test of known cases, outside the estimate above.

Build and install the package, generate four local branches per case
from the exact controlled workers and replay the commits through the
installed CLI. Use a scoped Git project with the original package code
and tests at the [pinned releases](field_cli.py), replacing only the
target function with the generated faulty source. Humanize needs a
version-only module normally generated during packaging. Retain ordinary
branch tips and intermediate commits. Compare distance, adaptive and
additive with the same eight-proposal budget and no reduction. Capture
command times, audit the decisions, and apply every exported answer with
Git. Run each unsuccessful task's reproduction.

For acceptance require all 64 other inputs and the upstream test group
on each case. Run the stock tests from each supplied package with pytest
and require the expected test count without skips. Check the negative
base and every original input independently. Require two confirmations
of each new answer. No private test data belongs in the repair
contract. These are seeded restorations, unrelated to a live agent's
likelihood of producing these exact mistakes.

## Transfer results

Across the 216 draws, 32 pools already had a passing input. Of the
**184 failed pools**, the distance rule recovered 111 (60.3%) and the
default recovered 113 (61.4%). Distance won on 13 that the default
missed and lost 15. With **one** proposal the counts were 30 and 19.
It beat the simple hill climber using the same distances, gaining 33
and losing one. Replacing the distances by failure bits recovered
113 at full budget. This is a reason to keep the feature optional.

The learned table recovered 109. The direct method recovered 111.
Using untrained worker votes recovered 110. Relative to direct ranking
the table gained three and lost five after 346 seconds spent on
training. Keep this experiment out of the product. An observed worker
decision to discard code can have several causes.

| Function | Failed | Adaptive | Binary | Scalar | Distance | Learned |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Humanize file size | 15 | 11 | 11 | 9 | 15 | 11 |
| More Itertools windows | 21 | 20 | 21 | 10 | 21 | 20 |
| More Itertools batches | 24 | 7 | 7 | 4 | 10 | 8 |
| dateutil Easter | 22 | 14 | 14 | 7 | 9 | 13 |
| Werkzeug ranges | 19 | 19 | 19 | 19 | 19 | 18 |
| Slugify truncation | 13 | 13 | 13 | 13 | 13 | 13 |
| CPython RGB to HSV | 22 | 15 | 14 | 6 | 12 | 14 |
| CPython HSV to RGB | 24 | 11 | 11 | 8 | 8 | 9 |
| CPython YIQ to RGB | 24 | 3 | 3 | 3 | 4 | 3 |

Every new success restored the exact function. No public winner
failed the other 64 inputs. The first failed pool for each distinct
faulty source gives 84 distance recoveries and 87 adaptive from 153.
Those rows still reuse functions, worker procedures and examples.

| Method | New | Miss | On first proposal | Extra programs | CPU s | Wall s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Select | 0 | 184 | 0 | 0 | 8.59 | 339.9 |
| Whole unions | 22 | 162 | 1 | 1,408 | 9.85 | 374.5 |
| Recurring edits | 5 | 179 | 4 | 391 | 8.80 | 339.5 |
| Greedy | 84 | 100 | 6 | 1,163 | 9.39 | 371.3 |
| Evolutionary | 37 | 147 | 3 | 1,360 | 9.45 | 371.7 |
| Random | 27 | 157 | 1 | 1,394 | 9.55 | 389.8 |
| Additive | 69 | 115 | 23 | 1,155 | 11.94 | 493.9 |
| Matched neighbors | 113 | 71 | 22 | 975 | 9.46 | 368.6 |
| Frozen | 59 | 125 | 10 | 1,203 | 13.15 | 537.5 |
| Adaptive | 113 | 71 | 19 | 978 | 11.49 | 477.3 |
| Direct | 111 | 73 | 22 | 1,004 | 9.55 | 373.6 |
| Worker votes | 110 | 74 | 23 | 1,010 | 9.45 | 373.5 |
| Learned votes | 109 | 75 | 23 | 996 | 16.81 | 733.0 |
| Binary | 113 | 71 | 23 | 987 | 9.64 | 377.4 |
| Scalar | 79 | 105 | 10 | 1,158 | 10.18 | 397.3 |
| Distance | 111 | 73 | 30 | 967 | 10.39 | 418.7 |

Each method paid for 3,196 base and input programs in addition to
the extras. The charge includes all workers, controls and acceptance
per episode, with 7.28 CPU seconds and 346.1 elapsed seconds for
training in the learned row. Shared function preparation took 0.22 CPU
and 3.13 elapsed seconds. File serialization and the independent replay
are separate. Elapsed times reflect heavy host contention. Inference
cost was zero for both worker generation and recovery.

## Recount and reexecute

[The records](results/distance.json.gz) contain every decision, reported
distance vector and cost. The [verifier](verify_distance.py) checks the
training counts, source split, query limits, distance rankings and all
totals offline. Its live mode regenerates the workers, reconstructs
source by replacing entire lines, and tests recorded programs without
calling the search implementation. It checked 9,844 distinct program
observations summed across the 216 draws. This counts repeated code on
different draws separately. The workers and test generator are shared.
The independent evaluator is part of this repository.

```sh
python3 -B -m bench.verify_distance
# After inspecting the pinned upstream functions in a disposable environment
python3 -B -m bench.verify_distance --live
```

Use `28a8af1` and a fresh directory to regenerate timing data with
`python3 -B -m bench.distance_study --out work/trial`. With the verifier
from current source, run
`python3 -B -m bench.verify_distance --pack work/trial --live --file work/rechecked.json.gz`.
