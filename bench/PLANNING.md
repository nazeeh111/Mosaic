# How much work does a trajectory repeat?

A profile of the first [12-module replay](ISOLATION.md) showed the
binding detector repeatedly parsing the same Python files. A worker
can try another change to the reader while the writer remains intact.
A file at each checkpoint needs an origin, even when its contents
match an earlier version. It does not need another identical diff.

The candidate indexes versions by path and exact text for one edit
space. It aligns each changed version once. It parses provider names
only if a changed span can contain a binding recognized by the earlier
matcher. A fast rejection here affects ranking hints only. Original
snapshots, dependencies, fragment boundaries, duplicates, conflicts
and patch bytes must remain intact. Make the random fallback list
only on demand, before the first ordinary proposal. Consuming random
numbers later in a proposal would change a seeded experiment.

## Timing plan

These are engineering measurements on exposed inputs. Preliminary
single runs on the 233-program history suggested a substantial saving
in construction. Test that history and all fourteen original historical
and transfer pools. Include null or negative results. Compare against
[the parent](https://github.com/nazeeh111/Mosaic/commit/b7c3043176ebd03a1ea26bc9ce412a6c81be5be7)
and the same parent with a simple per-construction cache of alignment
and name extraction. Run all six orders of the three implementations
in the same process after one untimed preparation and correctness pass.

For each original pool, charge construction of an edit space and
reconstruction of the original inputs as performed by the constructor.
Compare all coordinates, dependencies, masks and rendered identities
with the parent on every repetition. Combine the historical data by
summing paired round costs before taking medians. Also report individual
pools. Keep the artificial trajectory separate. Replay its scoped and
batched decisions at a one-proposal budget on recorded answers. Check
the actual source identity and role at every step, the decision reasons,
the winner and the residual. Measure construction and the complete
planning loop separately.

Use elapsed and process CPU seconds. Test execution, model inference,
archive loading, final confirmation, ledger writes, building the input
records, and comparisons made after stopping the timer are outside
this microbenchmark. Never translate these ratios to end-to-end
latency or to a model success rate. The [live trial](ISOLATION.md)
charges the processes separately. An exact hit on a planning speed
target would say nothing about tasks that do not repeat their inputs.
