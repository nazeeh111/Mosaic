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
