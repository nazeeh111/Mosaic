# Can a different explanation save a test run?

## Design before measuring the change

The [existing experiment](DEFER.md) measured a two-stage workflow.
After finding the nearest confirmed version, Mosaic picks a minimum
set of checks that no version has yet passed together. If some candidates
might still pass this set, Mosaic asks for their remaining outcomes.
An arbitrary tie between two sets of checks can therefore cost a real run.

For each row form a lower pass set from confirmed successes and an upper
pass set by treating each skipped check as a possible success. The smallest
conflict on the lower table bounds the true size from below. Any conflict
on the upper table is valid on the actual outcomes. **When both sizes
coincide, use the upper table's conflict and the lower table's deletion
witnesses.** A deletion witness is a version already observed to pass
the chosen checks except one. Only claim a minimum with a proof of the
lower bound. Always resolve the nearest version first.

A second change reduces the cost of finding the minimum. Collapse checks
that fail on the same minimal failure rows to their first representative,
and immediately answer when a common failure exists. Keep an explicit
limit on search. This changes no test verdict or worker proposal.

### Data and comparisons

Use the public tables already in the repository. All are retrospective.
The original study's totals and one review of the controlled study's
minimum flags were known. Ten of 1,175 unsolved controlled traces lacked
a minimum flag. No effect on command counts has been measured yet.

* Primary panel uses every search from `production.jsonl` and
  `transfer.jsonl`. Run every legal split of the public checks into a
  nonempty early block and a nonempty deferred block. Keep the old
  single-early-check split as a separate stratum. Count deferred batches
  and individual late commands, treating each deferred check as a command.
  Always measure the base in full. After any early failure, initially skip
  every late check. Hold the order of distinct programs fixed.
* Compare full measurement, the earlier rule from `v0.1.0`, compression
  alone and compression with the two bounds. Record all solves, misses,
  ties, gains, losses and unavailable proofs. Check the chosen conflict
  against every subset of the complete public table. Verify that the
  chosen version is fully measured and the actual best. Require a
  concrete observed deletion witness for every conflict member.
* Secondary panel uses all 216 controlled episodes, ten methods each,
  from `bench/results/experience.jsonl.gz` at `cbb6a92` on the separate
  experiment branch. Each trace has 48 public checks. Test the recorded
  complete outcomes, then the natural division into four groups of twelve
  contiguous checks, taking each group as the early block in turn.
  Check minimum cardinality independently on the complete table.
  Exclude no strategy. These are controlled faults on real functions.
* Count planning CPU and wall time separately. This is a simulation of
  when to request previously recorded observations. It cannot establish
  a live speedup. The number of distinct tasks is much smaller than the
  number of splits. Make no inferential claim from the repeated splits.

If the change helps, test the public command in a new disposable checkout
using one of the measured failure cases. Reuse the original code and tests
where feasible and record departures from the replay. Preserve the ability
to audit v0.1.0 decisions.
