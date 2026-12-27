# How many profiles are necessary to choose a patch?

## Design before the comparison

[The enlarged study](EXPOSURE.md#measured-cost-of-adding-earlier-submissions)
spent 46 extra instrumented runs on three issues. The shipped engine
already skips unknown outcomes and input pairs where one passes a
superset of the other. The comparison here is against **that engine**
at [eed8265](https://github.com/nazeeh111/Mosaic/tree/eed8265).
Keep the original all-profile count as a separate reference.

When profiles are expensive, can we ask only for the ones needed to
identify the next program in exactly the same order? This borrows
from [lazy edge evaluation in motion planning](https://arxiv.org/abs/1603.03490)
and [threshold stopping in ranked retrieval](https://doi.org/10.1016/S0022-0000(03)00026-6).
A profile belongs to a version and can settle many comparisons.

* Bound each unresolved pair by the union of tests its members pass.
  No single transfer can receive credit above that union. Require at
  least one changed region and account for the original tie order.
  Ignore a region if the paid-for side already rules out the direction.
  A second profile can only add to the set of tests that reached it.
* Spend a profile on a contender. Revisit earlier bounds as observations
  arrive. Release a concrete candidate only if no unresolved pair can
  rank before it, including its exact attribution. Preserve abstentions
  and skip a pair if a necessary profile failed. No new source syntax.
* Compare all three enlarged development cases. Apply the same code to
  every scored case of the [twelve-issue study](PARTIAL.md) as a
  supplementary analysis. Two of those scores and one control mismatch
  were known at design time. Leave the original protocol and results
  intact. This comparison uses saved public runs and profile data.
  No reserved test participates in search.
* Primary endpoint is instrumented process count through the first new
  distinct proposal, or complete abstention. Also measure through the
  original stopping point and the entire proposal stream. Charge profile
  costs from the saved observations and report planning separately.
  These are counterfactual savings on historical measurements. A new
  wall-clock run is needed to measure actual latency.
* Reject the optimization if any proposed tree, attribution or ordering
  differs on the same inputs. Check the complete output against the old
  implementation and stress it with randomized conflicting edits,
  missing observations, ties and empty cases. Never claim a failed
  profile, an unmeasured proposal or a time limit proves impossibility.

Elapsed time can change which candidates fit in a wall-clock budget.
The order requirement applies to deterministic inputs with count limits.
A tie or an ambiguous case can still require every eligible profile.

## Development replay

The [replay](lazy.py) checks the exact earlier source in Git by digest,
reconstructs every eligible patch, checks the saved profile digests
against the trial, and compares every mask and decision in order. It
also checks the distinct program prefix against the historical run.
Independent copies of the edit space prevent a warmed syntax cache
from benefiting the second planner.

| Django case | Original all | Shipped eager | First distinct or abstain | Through stopping | Full stream | Proposals |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 16560 | 19 | 13 | 12 | 12 | 13 | 145 |
| 11885 | 18 | 16 | 9 | 9 | 9 | 0 |
| 16950 | 9 | 7 | 7 | 7 | 7 | 0 |
| **Total** | **46** | **36** | **28** | **28** | **29** | **145** |

The first implementation saved one of 36 calls to reach the first
proposal or abstention. That motivated checking the length of the
opposite span. A deletion can leave **no line to reach** in one
version. If no favorable test hit the other version either, that region
cannot participate. This revision saved seven more calls on the same
development sample. All proposed programs, order and provenance agreed
with the reference. The second proposal list on 11885 was still empty.
That is valuable information about cost and no improvement in recovery.

The [per-issue records](results/lazy.json) charge 2,078.4 profile wall
seconds and 77.2 child CPU seconds to the shipped baseline. Through the
same stopping points the new plan would charge 1,482.1 and 56.5
respectively. The remaining measurements are identical. Locally timed
planning CPU was 0.812 versus 0.116 seconds through those stopping
points and 0.812 versus 0.830 to list every proposal. The old planner
orders everything before its first yield. These timings exclude input
decomposition and file I/O. Cost differences are specific to these
traces. A fully ambiguous task can have no savings.

To reproduce from a full Git clone, [regenerate the enlarged observations](EXPOSURE.md#verify-or-rerun),
keep the same `MOSAIC_BENCH_DATA`, then run `python3 -B -m bench.lazy`
on the current version. Read `lazy/partition.json` in the data directory.

### Fresh trials specified after the replay

Repeat the largest observed saving, 11885, twice per strategy in
the order eager, on-demand, on-demand, eager. This deliberately selected
stress case tests the projected difference on an **unsuccessful** search.
For each search create a new checkout and independent parse cache.
Execute every base, donor, requested profile and one fallback proposal in
a fresh process. Do not share outcomes between strategies. Require the
same trace, status and residual, and compare all observed checks and line
hits with the prior measurements. Count every process, CPU time and
elapsed solve time. Report setup, grades and any resumptions separately.
If resuming a search, omit its interrupted wall interval.
The native [driver](lazy_live.py) uses the three public tests with
SQLite. No model, oracle or reserved test participates in nomination.

## Fresh native result

[Four consecutive searches](results/lazy-live.json) reproduced the same
trace, public outcomes and residual on Django 11885. All four used the
entire one-proposal budget without a solution. There were no resumed
intervals. Both policies tested the base, 17 inputs and one additional
program. The difference was seven fewer instrumented processes per
search.

| Order | Policy | Profiles | Total test processes | Search seconds | Child CPU seconds |
| ---: | --- | ---: | ---: | ---: | ---: |
| 1 | Eager | 16 | 35 | 2,212.78 | 73.39 |
| 2 | On demand | 9 | 28 | 1,595.41 | 54.45 |
| 3 | On demand | 9 | 28 | 1,614.51 | 56.59 |
| 4 | Eager | 16 | 35 | 2,101.47 | 72.31 |

Mean measured search time fell from 2,157.12 to 1,604.96 seconds
(25.6%). Mean child CPU time fell from 72.85 to 55.52 seconds (23.8%).
The 126 test processes include no new inference. The measured interval
is the search itself. Setup, downloads, edit decomposition and checkout
construction were outside it. No answer reached independent grading.
The timing evidence is limited to this deliberately chosen case under
variable load. After preparing the earlier exposure study, repeat with
`python3 -B -m bench.lazy_live` on [21f3b10](https://github.com/nazeeh111/Mosaic/tree/21f3b10).

[The supplementary replay](results/lazy-partial.json) over ten other
calibrated issues reduced eligible profiles from 12 to 7 for both the
first proposal or abstention and the full stream. Only two issues
had complementary input pairs. All five saved calls were on 13195.
The historical time associated with the profiles fell from 338.9 to
211.2 seconds and from 22.5 to 13.4 CPU seconds. These are replay
charges. The primary experiment still charges its original 120
profiles. Use `python3 -B -m bench.lazy --partial` after reproducing
[that study](PARTIAL.md).
