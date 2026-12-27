# Can an unresolved job help a later one?

This is a controlled study of recurring edits. It does not measure the
performance of live language models. The development functions were
Arrow's calendar conversion, Click's help summary and Boltons' range
formatter. A first attempt to transfer a global ranking lost to the
existing adaptive search on those functions (20 versus 32 recoveries in
69 failed pools, leaving out the current function when fitting the
ranking). In a diagnostic replay on the same functions, comparing
specific line alternatives across different failures looked more useful.

Freeze the implementation and driver before opening the following
results. Keep the default search unchanged. Use the nine other functions
in [the existing manifest](kernels.json) in manifest order. Draw episodes
20100 through 20123 inclusive on each. These functions have been used
in other studies here. Draws can produce the same faults. Count both
episodes and distinct faulty sources. Conditions for a useful transfer are
unusually favorable here. The same lines recur with different faults,
and all tasks on a function pursue the same behavior.

* Four deterministic repair workers each see 12 of the 48 public examples.
  Preserve each trial, including edits they abandon. A missed input pool
  has a failing base and no successful snapshot. A recovery must be new
  and pass all public and 64 separate examples. Check exact restoration
  separately. The first proposed solution ends a method's search. No
  acceptance result may influence a later search or a history update.
* Compare selection, compatible whole unions, consensus, additive, greedy,
  seeded evolution, matched single edits, adaptive and adaptive with the
  failure record. Add a competitor with the same nomination mechanism
  that votes for the version of each line more common in prior faulty
  sources. It uses the same prior tasks, including failed tasks that
  provided no directional votes. A common source can be correct. Test
  whether pairing observations adds anything over this simple prior.
* Give every search up to eight extra trees, including failed proposals.
  No reductions. Charge each its public measurements, generation and
  independent evaluation. Count each prepared shared cost once per method
  as if run alone. Count building and applying the history in the
  appropriate methods. Separate one-time source setup. Report actual CPU
  and elapsed time, misses, false positives, first hits, warm and cold
  starts. No model calls or paid services. Host time varies with load.
* Start each function cold. After sealing every method's decisions for
  an episode, retain at most one record per source using the first
  publicly unsuccessful input pool. Use the zero-additional-query report.
  Only the public observations on original workers and the base can
  teach the next task. Exclude all history sharing the current faulty
  source, even for a different seed or different workers. Keep repeated
  episodes. Never move a later observation to an earlier point.
* Evaluate paired gains and losses against the incumbent and the
  history-based baseline. Report every function. Do not claim transfer
  to unrelated code or infer a general agent recovery rate.
