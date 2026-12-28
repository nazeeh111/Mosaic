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
