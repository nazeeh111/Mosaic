# How much of an incomplete test run must we finish?

## Decision before comparing outcomes

The [two-bound rule](CERTIFICATES.md) requests the rest of a candidate's
checks whenever it could change the nearest program or the smallest
conflict. One newly observed failure might already remove the need for
every other test on that candidate. Try executing just one check, then
recompute the proof before continuing.

These are retrospective tables. We know the earlier outcomes, the
two-bound comparison and the execution costs of three live diagnostics.
This study changes the unit of measurement. In the previous simulation
the late block ran in full once reached. Here the initial evaluation
follows the CLI for every strategy, including the incumbent. It runs
all early obligations, then the late commands in order until the first
failure. The base always runs in full. Use only recorded outcomes.
Do not change which source trees each original search proposed.

### Four policies

1. **Row** runs every remaining command on the selected candidate, as
   in `ae66de6`. All four methods select the same kind of candidate
   using the existing proof procedure after each request.
2. **Ordered** runs the first outstanding command in contract order.
3. **Frequency** runs the outstanding command with the highest observed
   failure rate. Add one success and one failure to each check's counts.
   Use no outcomes hidden by early stopping. Ties use contract order.
4. **Targeted** uses frequency when seeking the nearest witness. When
   a version could disprove a conflict, choose among the unknown members
   of that conflict only. Recompute after each outcome.

Report all four. The primary comparison is targeted against row on
the fourteen real issues. Compare targeted with ordered and frequency
before deciding whether a more complicated ranking mechanism is useful.
A changed number of tests cannot change the requirement for a fully
measured nearest program, an actually observed failure on every
unsolved version and verified single-deletion witnesses. Never infer
a successful test.

### Panels and costs

* Use every split and trace in the two-bound study. Report the fourteen
  issues and nine controlled functions separately. Keep every successful
  trace. Charge all public test obligations reached even if the task
  is unresolved. Preserve both increases and decreases. Count commands
  individually in the simulation. A real batch probe cannot be split
  by the scheduler.
* Add the twelve original assignments in `partial.jsonl`. On each
  calibrated issue use the original controls and distinct input trees
  with complete mapped verdicts. The early checks are the original
  public tests in the full table. Count unusable inputs and unscored
  issues separately. Do not borrow recalibration results or impute a
  passing grade. These tests originally ran in batches. Cost savings on
  this panel describe a hypothetical per-test runner only.
* Compare against a lower bound on the extra checks needed for the
  nearest program. The final witness needs all its missing tests. Each
  competitor needs at least enough further **failures** to rule out
  a better score or an earlier tie. This bound ignores the extra cost
  of proving a minimum conflict and the need to discover failures.
  It is optimistic even with a deterministic contract.
* Verify minimum sizes against the full ground truth independently and
  record the number of unavailable proofs, the chosen witness and
  conflict, calls and planning time. Report any change in which
  programs pass. These panels overlap earlier experiments. They cannot
  establish general superiority or wall-clock acceleration.

If the basic principle survives these checks, test the actual CLI with
the earlier three live tasks and test orders. Preserve every miss and
charge confirmations. Use a separate comparison to check whether varying
the choice of which deferred test to run warrants a product change.
