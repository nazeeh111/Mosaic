# Can an unsolved task change the order of edits on unfamiliar code?

[Exact line comparisons](EXPERIENCE.md) rarely transfer between unrelated
tasks. An edit to a comparison or arithmetic operator can occur in many
different programs. Can the results of testing those alternatives improve
a later search? Keep every candidate subject to the original execution
contract. No training outcome can count as a passing test on the new job.

[Prophet](https://people.csail.mit.edu/rinard/paper/popl16.pdf) learned
repair preferences from successful fixes. [SeAPR](https://lingming.cs.illinois.edu/publications/icse2022b.pdf)
uses measured patch results to reorder further candidates during repair.
Here the only historical labels are public outcomes from earlier
**unsolved worker pools**. There is no claim of priority for learning to
rank edits. This controlled experiment tests whether these particular
counts transfer to different repositories.

## Building the table

Use the [existing controlled workers](kernels.py) on the 12 earlier
[pinned functions](kernels.json). For each function generate the 24
draws with seeds 51800 through 51823. Retain every attempted edit
including local reversions. Before any recovery, observe 48 public
results for each distinct program. Exclude a pool with any public pass
and keep just the first failed draw per distinct faulty source. A
worker failure can still contain evidence about an individual edit.

1. Compare every pair of observed programs differing in exactly that
   edit. Pool the counts of checks gained and lost across the pairs.
   Prefer the side with more gains. Ignore ties.
2. Identify the two replacement strings in sorted order. Combine them
   separately with five contexts. Use the pair alone, the left neighbor,
   the right neighbor, both neighbors and the kind of line. Treat
   identifiers and numbers as categories. Distinguish if, elif, else,
   return and for from all other lines. Use digests of these keys.
3. Combine signed observations for each function and line. Each such
   site supplies at most one vote per key, even with many training
   failures. Divide the vote margin by the total votes plus two.
   Orient the preference to the present direction of change, average
   the five scores, then double the result. Unseen contexts give zero.

The [table](learned_order.py) has counts and digests. It need not store
the code or patch text. Hashing a small vocabulary does not hide it.

## Searching the new program

Add three signed ratios to that prior for each edit. Each ratio is
the difference in counts divided by their sum, or zero without evidence.

* For pairs differing only in that edit, count public checks gained
  versus lost.
* On those same pairs, count decreases versus increases in
  [public distances](DISTANCE.md). Magnitudes do not affect this vote.
* Count checks ever passed only with the edit versus only without it.

Round the total to five decimal places. Try all favored changes
together, keeping the best program's choice on ties. Rank observed
programs by more public passes, then smaller distance sum, fewer edits
and lower mask value. A mask is the integer encoding a set of edits.
If the full proposal was observed, maximize the sum of edit scores
over the untried one-edit neighbors of the top five programs. Break
ties by proximity to the best, then fewer edits and lower mask. If
there are no such neighbors, try the best move from the first
available anchor among the top 16. Test the resulting source, then
update the public counts.

## Protocol before transfer

The previous distance panel informed the design. Its 184 failures are
development examples. Sweeps varied how votes were learned, context
width, weight, neighbor order and distance treatment. In an exploratory
leave-repository-out replay one combination restored 134 functions.
Alternatives learning from the highest-ranked program restored up to
133. These comparisons reuse exposed tasks, test examples and workers.
The transfer trial fixes the [driver](learned_order_study.py) first.

Use [nine more packages](learned_order_inputs.json), one function from
each. The functions cover edit distance, matrix pattern scoring, two
calendar computations, an angle, file sizes, spreadsheet references,
RGB parsing and bidirectional text. Select by static inspection for
bounded execution and enough candidate operators. No repositories
overlap with the training split. Inputs, lexical fault procedure and
repair workers remain controlled. This is a study of fault repair on
isolated upstream functions. It cannot estimate agent success on
repository issues.

* Use the first ten reversible substitution sites whose individual
  mutation changes a public result. Exclude a function with fewer
  than four eligible sites. Record its count. Keep every draw from
  92800 to 92823 on each eligible function. The number generator
  chooses three or four faults, capped at one fewer than the
  available sites. A draw can repeat a previous source.
* Use all four workers and all intermediate proposals. Each worker
  pursues 12 public examples. Observe all 48 for recovery. Exclude a
  passing base or any public success among the inputs from the primary
  denominator. Stop at first complete public pass, exhaustion or eight
  additional distinct programs.
* Compare selection, whole combinations, consensus, greedy, random,
  crossover with mutation, additive, paired, frozen, adaptive and
  distance. Compare the new rule with current evidence alone
  (`current`), counts from faulty base frequencies (`frequency`),
  counts from each pool's best public program (`best`), and an
  exploratory local rule (`ordinal`) that doubles exclusive public
  support and chooses one neighbor at a time. Include a comparison
  without distance hints both with and without learned preferences.
* Seal public decisions before generating the 64 reserved inputs.
  [Reconstruct](learned_order_check.py) the programs from whole-line
  choices independently of Mosaic's edit extraction. Replay the public
  measurements and custom decisions, check the original function,
  verify every individual input, and confirm selected programs twice.
  After a miss, replay a closest observed witness.
* Count a recovery only if the selected program is new to its pool
  and passes all public and reserved inputs. Report gains, losses,
  unsuccessful searches, public passes rejected later, exact
  restorations, first proposals and the first failure per distinct
  source. Count multi-worker results only if no single worker's
  combined history provided all the required edits.
* Charge each method for setup, input generation, search, rechecks
  and controls. Charge learned methods for historical work and
  fitting. Report process CPU and wall time. These scripted workers
  and recovery use zero inference calls. The timings measure local
  compute and omit commercial prices.

## Correction after the public seal

The [frozen trial](https://github.com/nazeeh111/Mosaic/commit/20e9244d6b8b3a06dafb3bd370cafb4ed6140488)
and [public decisions](https://github.com/nazeeh111/Mosaic/commit/f125d9bd6da811f0919d610cb27a4319a1a09cb7)
preceded the first grading attempt. It rechecked four packages and stopped
at Rich before writing a grade. That run took 208.15 seconds elapsed and
9.73 seconds of CPU time. The generator for Rich could produce only
84 distinct inputs. All eight other packages reached 112.

Keep all 84 Rich inputs in their original order. For grading only, append
the first 28 new sizes given by the radix raised to the unit plus an
offset. Iterate offsets from 2 through 9, then units 0 through 5, then
radices 1000 and 1024. This leaves the original 48 public inputs and all
search decisions unchanged. The [regression test](../tests/test_learned_order.py)
checks the original 84 by digest and verifies all nine input splits
without executing the target functions.

## Reproduction

Run from this revision with Git and Python 3.14. Input files are fetched
on demand and checked against the digests. Use an isolated environment
for reviewed code. Keep checkpoint files between interrupted attempts.
The last command audits a completed record offline.

```sh
python3 -B -m bench.learned_order_study work/order
python3 -B -m bench.learned_order_check work/order/public.json.gz
python3 -B -m bench.learned_order_check work/order/public.json.gz --grade work/order/grade.json.gz
python3 -B -m bench.learned_order_check work/order/public.json.gz --check work/order/grade.json.gz
```
