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

Of 30 submission archives, 18 met the eligibility and application
criteria. Retain the other 12 exclusions in the original roster.
Reapply the 18 and match each tree and patch to the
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

## Result

All 19 programs produced stable values in both orders. The six public
predicates agreed with the original measurements. Of 65 tied submission
pairs, 14 differed in total upstream failures and errors. The other 51
had equal totals. Equal totals can hide different failures.

| Question group | Split among 14 different | Split among 51 equal | Additional different pairs after raw values | Different pairs split only by this group |
| --- | ---: | ---: | ---: | ---: |
| Raw values behind the predicates | 1 | 9 | — | 0 |
| Add or remove one element | 1 | 9 | 0 | 0 |
| Worker type and display | 1 | 3 | 1 | 0 |
| Other issue expressions | 3 | 13 | 3 | 2 |

Among pairs with **unequal failure totals**, the worker distinguished
one extra pair after the raw values. The issue also distinguished it,
plus two others. Among pairs with **equal failure totals**, perturbations,
worker questions and issue expressions separated 0, 3 and 12 additional
pairs after raw values. Of these, one pair was unique to the worker and
ten to the issue. Neither outcome indicates which program is correct.

This small comparison gives no reason to put archived questions ahead
of the issue on the unequal-total criterion. It does motivate
looking at requirements dropped during test writing. In the
[representation experiment](PROMOTION.md) we check equality and explicit
conversion against independently specified set semantics. No answer
printed by a worker is part of the acceptance condition.

The [record](results/observations.json.gz) contains all 38 observations,
the counts of omitted actions and fingerprints for the retained questions.
The 39-file scan took 1.09 elapsed and 0.16 CPU seconds. Preparing
the 18 submissions took 40.52 seconds. Fresh checks cost 1,037.59
elapsed and 81.59 child CPU seconds, plus 8.47 elapsed and 0.06 child
CPU seconds in measured checkout preparation. Groups shared interpreters
within each program. These timings exclude archive downloads, earlier
inspection and development runs. Worker costs remain unknown.

### Repeat

`python3 -B -m bench.verify_observations` checks the accounting offline.
To re-read the inputs, prepare the Python trajectories in `new/` under
`MOSAIC_BENCH_DATA` with the [excerpt source pins](excerpt-inputs.json).
Use Python 3.14.7 for the expression digests. These steps only read
data and verify the checksums.

```sh
python3 -B - <<'PY'
from bench.evidence import ROOT, read
from bench.sources import DATA, source
from bench.traces import PUBLIC
for key, pin in read(ROOT / "excerpt-inputs.json").items():
    if pin["stage"] == "python":
        case = key.rsplit("-", 1)[1]
        source(f"{PUBLIC}/trajs/{key}.traj.json", pin["trace"], DATA / "new" / f"{case}.traj.json")
PY
python3 -B -m bench.verify_observations --sources "$MOSAIC_BENCH_DATA"
```

For live trials use the [expansion environment](EXPANSION.md#calibration-and-replay),
including the 30 prediction and result archives, historical dependencies
and `MOSAIC_BENCH_PYTHON` pointing to Python 3.11.15. Run in a disposable
environment. Inspect the submitted changes in `review/` before executing
them. The [observer](fixtures/sets.py) contains only reviewed expressions.
We used a recursion limit of 256 after loading SymPy, as in the amended
historical evaluation. An exception type is an observation.

```sh
D=$(mktemp -d)
python3 -B -m bench.observe_sets prepare --out "$D"
# Inspect "$D/review" before proceeding.
python3 -B -m bench.observe_sets forward --out "$D"
python3 -B -m bench.observe_sets reverse --out "$D"
python3 -B -m bench.verify_observations --pack "$D" --sources "$MOSAIC_BENCH_DATA" --file "$D/observations.json.gz"
```
