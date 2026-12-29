# Can a discarded question expose an inadequate test?

A worker can print an expression to decide what to do next. Even a
wrong answer may expose a missing input for a test author. Study the
input separately from the answer. Never use a printed value, a worker's
claim or a successful shell exit as a correctness label.

## Development protocol

Look only for direct, paired `python -c` actions in the 39 Python
episodes from the [display screen](EXCERPTS.md). The parser recognizes
a small, inspected set of names and straight-line expressions. Record
source coordinates and fingerprints. Reject incomplete snippets, shell
expansion, ambiguous replies and unresolved names. Do not execute the
scripts. The parser is a filter for human review, with no claim that
the resulting calls are safe. The name list was informed by these tasks.

A preliminary scan retained 42 distinct inputs across 11 jobs, counting
distinctness separately per job. Six jobs also had calibrated outcomes
in the [original results](results/historical.jsonl) or the [expansion
study](EXPANSION.md). Among their 104 comparable submission pairs tied
on public outcomes, 14 differed in total upstream errors plus failures.
All 14 occurred on SymPy 20438. These are pairs from overlapping
programs. They do not constitute independent trials.

Focus on that issue as an exposed development case. A worker printed
the type and string representation of a product rewritten as a finite
set. **The original issue also mentions rewriting the product.**
An advantage here could come from the issue alone. No test of novelty
or performance on unseen tasks is possible on this example.

Reapply all 18 submissions and match each tree and patch to the
[archived measurements](results/expansion.jsonl). The 18 programs
failed the five-method suite, including five that passed all six public
checks. Record an unmodified base as well. In fresh processes compare

* values, types and exception types behind the six public predicates,
* two simple perturbations of the subset question, adding and removing
  one element in the explicit product,
* the two printed observations, implemented by hand, and
* the other two example expressions in the issue, intersection symmetry
  and simplification of symbolic equality.

Use Python 3.11 for the historical SymPy code. Report disagreement with
the earlier public bits, including differences from Python 3.9. Run
each program twice and reverse question group order in the second run.
An unstable or missing record cannot count as a distinction. Disclose
all lost pairs. Count separated pairs with equal and different total
upstream failure counts and repeat for pairs tied after raw values.
Also report how many distinctions from the worker remain when all the
other observations are already available. Charge setup and all processes.

No further label may be inferred from these splits. If a distinction
can be checked independently by a mathematical property, test that
property against the original issue on a separate development task.
Require fresh acceptance on independent checks, compare against direct
retrieval, simpler individual edits and ordinary combinations, and
include all unsuccessful attempts. The worker's observations have no
authority to change the acceptance policy.
