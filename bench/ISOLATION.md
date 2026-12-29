# Reuse and reconstruction across independent modules

## Development protocol

The [file study](FACTORS.md) asks whether behavior transfers across
real file boundaries. A different question is how well the harness
works when the boundaries are part of the test contract. Use the twelve
[reviewed functions](kernels.json) from the earlier [fault experiments](CONTROLLED.md).
Work with a single temporary Git project containing a module per function.
This creates a controlled maintenance task. It is not a reported issue
in any individual repository. The examples and generator are familiar.
No model inference occurs in generation or recovery.

Choose one observable lexical fault in each module using a seeded draw
from the fixed generator. Four independent deterministic workers visit
all modules in separately shuffled orders. Run the existing five-step
walk against each module with twelve visible examples per worker. Start
each module from its original broken state, retaining that worker's
earlier edits to the other modules. Record every attempted version,
including abandoned ones and the full terminal state. No agent receives
the correct source or initial fault location. All workers see the same
possible edit sites. A successful input counts as selection.

Give each module a single named check with 48 public examples, and
require the combined program to load and give the first public answer
on every module. Keep those files independent by construction. This
last check cannot distinguish many interaction bugs. A separate set of
64 examples per module checks generalization, even if the public checks
all passed. Preserve overfitting. No private observation can change
a public nomination.

* Use 12 seeds starting at 290001. For each seed use all twelve modules
  and the first 3 and 6 in manifest order as smaller tasks. The
  36 opportunities have considerable overlap. Measure the first new
  proposal with selection, ordinary adaptive, paired, greedy, whole,
  random, additive and the new scoped join with adaptive fallback.
  Also copy the first successful version per module. This last baseline
  understands the test decomposition. Report how many input pools
  have no passing version for at least one component. A tie with the
  simple file policy limits what we can attribute to the join.
* For the in-memory mechanism comparison, reuse complete program
  measurements across strategies and count each strategy's requests.
  Retain the full input costs, planning charges, any deferred observations
  and the cost of checking all unique public nominations. Measure total
  physical time separately. These times exclude external process startup.
* Use the first 12-module seed for a separate live timing trial regardless
  of the result. Start each arm with an independent, empty ledger, the
  same snapshots, budget one, no deletion reduction and two fresh
  confirmations. Compare scoped reuse with the same task and reuse
  disabled, then a single process per program that batches all checks
  and the ordinary adaptive planner. Also compare an ordered deferred
  version if available. Recheck all conclusions and exported patches.
  Include unsuccessful searches, elapsed time, child and parent CPU,
  checks actually executed and cache hits. A process-count reduction
  need not translate to an elapsed-time benefit. Do not count all
  three throughputs as independent observations.
* Keep preparation cost, generation, search, independent replay and
  post-run auditing visible. Compare outcomes and observations before
  interpreting performance. Treat tenfold improvement as a target.
  A speedup against the slowest baseline cannot establish that target
  against the fastest applicable alternative. No inference cost accrues.
  Actual prices for CPU and the cost of designing these experiments
  are outside this controlled comparison.

The isolation contract is meaningful when a project must support both
old and new neighboring components. A real migration might need two
changes to land at once. Unscoped joint checking is essential there.
Use [the integration guide](../docs/usage.md#reuse-a-check-across-different-programs)
to decide whether this contract is suitable.

## Frozen choices before scoring the extra examples

The [36 decisions per method](results/isolation-search.json.gz) include
6,000 checkpoint observations. Five pools already contain a public
pass. Of the 31 remaining, the scoped policy finds 14 public passes,
direct first-file copying 13, paired search four and ordinary adaptive
search two. No other arm finds a new public pass. The scoped policy's
one additional success over copying comes from its fallback. On 18
pools a component has no passing observed version.

The canonical JSON digest is
`6b08a88186546867b55de899c32db810ae52dffa00f8315f6df0c1d2224e43d4`.
These are search observations. The next step is to check every public
nomination on the 64 extra examples per component without changing the
nominations. Generation, caches, traces and the public example masks
can be checked with `python3 -B -m bench.verify_isolation`.
