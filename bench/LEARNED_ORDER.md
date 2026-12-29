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

## Held-out results

**The learned ranking recovered 88 of 191 failures (46.1%).** Removing
the prior recovered 89. The strongest method here used distances with
no historical training and recovered 97 (50.8%). This evidence supports
keeping the learned rule experimental.

The 288 training draws produced 255 failed pools, 219 distinct failed
sources and 81 keys. All nine transfer packages had enough sites. Of
216 draws, 25 had a passing input. All 25 also passed the reserved
checks. The remaining 191 pools contained 2,728 distinct worker
proposals counted within pools. Every accepted recovery exactly
restored its upstream function. No public winner failed the reserved
checks. The [grade](results/learned-order-grade.json.gz) is tied to
the [public choices](results/learned-order-public.json.gz).

“Distinct” takes the first failure for each of 162 faulty sources.
“First” counts recoveries on the first new proposal. “Multi” requires
edits from multiple worker histories. Probes count additional programs.
Times are in seconds for each method across the whole transfer run,
including shared setup and checks. Learned rows also pay the full
historical generation cost of 6.27 CPU seconds and 148.16 elapsed
seconds, plus fitting. The host was shared, so elapsed time varied.

| Search | Recovered | Missed | Distinct | First | Multi | Probes | CPU | Elapsed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Distance | 97 | 94 | 74 | 30 | 48 | 1,075 | 8.65 | 224.15 |
| Ordinal | 93 | 98 | 71 | 27 | 45 | 1,096 | 8.65 | 221.17 |
| Current evidence | 89 | 102 | 69 | 25 | 41 | 1,151 | 8.69 | 223.73 |
| Best prior | 89 | 102 | 68 | 20 | 37 | 1,127 | 15.08 | 383.01 |
| Learned votes | 88 | 103 | 68 | 24 | 36 | 1,112 | 15.03 | 381.04 |
| Frequency prior | 84 | 107 | 64 | 26 | 35 | 1,124 | 15.04 | 382.14 |
| Pass/fail with votes | 79 | 112 | 59 | 21 | 35 | 1,142 | 14.49 | 361.22 |
| Adaptive | 69 | 122 | 50 | 9 | 26 | 1,243 | 9.88 | 266.41 |
| Paired | 69 | 122 | 50 | 21 | 26 | 1,228 | 8.15 | 213.51 |
| Pass/fail alone | 68 | 123 | 48 | 16 | 27 | 1,220 | 8.15 | 209.91 |
| Greedy | 62 | 129 | 44 | 5 | 21 | 1,315 | 8.07 | 211.00 |
| Additive | 48 | 143 | 32 | 11 | 13 | 1,312 | 9.77 | 266.77 |
| Frozen | 25 | 166 | 16 | 1 | 9 | 1,441 | 13.29 | 364.82 |
| Crossover and mutation | 23 | 168 | 15 | 2 | 6 | 1,457 | 8.13 | 217.75 |
| Whole combinations | 15 | 176 | 6 | 0 | 1 | 1,488 | 8.35 | 209.13 |
| Random | 15 | 176 | 9 | 1 | 3 | 1,483 | 8.04 | 208.44 |
| Consensus | 3 | 188 | 2 | 3 | 0 | 450 | 7.60 | 195.37 |
| Selection | 0 | 191 | 0 | 0 | 0 | 0 | 7.43 | 187.73 |

Learned votes gained 10 and lost 11 against current evidence, gained
18 and lost 27 against distance, and gained 30 and lost 11 against
adaptive. With **only pass/fail feedback**, adding the votes gained 20
and lost 9. The net improvement of 11 came from two packages. Convertdate
gained eight and GeographicLib gained nine, offset by losses of one on
Jellyfish, four on QRCode and one on XlsxWriter. Four packages tied.
These draws share functions and many share sources.

For the experiment as run, search cost 90.42 CPU seconds and 2,677.69
elapsed. A public audit took 1.89 and 43.29 seconds. The corrected
independent grading run took 19.79 and 538.62 seconds, followed by
an offline audit at 2.15 and 51.17 seconds. Including the stopped
attempt above, this totals 123.98 CPU and 3,518.92 elapsed seconds.
The comparison used zero model calls. The case studies below are
separate.

### Which misses were avoidable?

The [retrospective report](learned_order_report.py) replays the fault
indices against the ordered set of changed lines across each function.
Every possible site occurred somewhere on the panel. Each site offers
one reversible choice. Therefore the original text can be restored
exactly when every injected site is present in that pool. The report
checks the reconstructed choices against every accepted answer.

Of 191 failures, **175 had all the edits**. Restoring the original
required at least one, two or three worker histories in 79, 94 and two
pools respectively. Across all 18 methods, 129 pools were solved at
least once. Another 46 had all the edits but every search missed,
including 29 requiring multiple worker histories. Each of the other
16 lacked exactly one line change. This last test concerns the
original text. Different code could implement the same behavior.

### Can an unseen check justify a new task?

Only after the main comparison, take the **62 pools missed by every
method**. Combine all 18 methods' public records within each pool.
The earlier searches had already measured 3,710 programs. In 55 pools
at least one check had never passed. **40 of those 55 still had a
passing combination.** Treating an observed failure as proof that the
worker edits cannot solve it would have missed those 40.

The [separate replay](learned_order_residual.py) measured all 21,184
programs across these pools, including 17,474 previously untested
combinations. Each pool had at most ten binary choices. The replay
used the original public examples only. Exactly 46 pools had a
public pass, with one passing program apiece. This is an expensive
retrospective upper bound within this edit space. No additional
recoveries enter the held-out comparison.

How much could a smaller follow-up search find? Order untested programs
by the number of edits differing from a starting point. Break ties by
fewer edits from the broken base, then lower mask. Compare starting
from the base with starting from the best previously measured program
by public passes, then the same tie breakers. Stop at the first
public pass or the stated budget. Probes are total additional programs
across all 62 pools. These comparisons reuse the combined search history.

| Further probes per pool | From base | Probes | From best observed | Probes |
| ---: | ---: | ---: | ---: | ---: |
| 8 | 3 | 494 | 13 | 457 |
| 32 | 15 | 1,821 | 25 | 1,498 |
| 64 | 32 | 3,066 | 38 | 2,520 |

Exhausting all unmeasured programs one edit from **any** previously
measured program reached 41 public passes in 8,850 additional probes.
Allowing up to two edits reached all 46 in 15,626 additional probes.
The [complete table](results/learned-order-residual.json.gz) took 8.40
CPU and 222.64 elapsed seconds to produce. A second pass assembled
the programs through Mosaic's edit engine instead of line replacement
and independently scored every mask. All public scores agreed.
It took 8.39 CPU and 211.65 elapsed seconds.

In 16 pools no combination passed. Fifteen had an individually
unreachable check. One had a pair of checks that could only pass
separately. To justify a minimum, the checker confirms that every
program fails at least one member of the proposed set, then finds
a passing witness for every smaller set of size one less. The
closest program improved in four pools. The total missing checks
on the 16 closest programs fell from 487 to 456. A minimum
incompatible set and the checks still missing on a particular
program answer different questions.

For example, in Jellyfish draw 92807 all 512 programs were checked.
Of these, 32 passed check 1 and 256 passed check 13. None passed
both. The best previously observed program missed 12 examples.
The closest program after enumeration misses four, all with an
empty first string. The handoff writes this function and reports
the failing inputs, expected outputs, the minimum pair and the
checks to preserve. The checker rejected the unchanged witness
with 44 of 48 passes. As a separate manual control, returning the
length of the second string for that branch passed all 48 with no
regressions. This control is excluded from automated results.

Print the accounting offline, independently replay every score,
or generate the example handoff. The last command runs the proposed
Python in the current interpreter. Use only reviewed code in an
isolated environment. Before editing the candidate it exits with
status 1 to reproduce the failure.

```sh
python3 -B -m bench.learned_order_residual
python3 -B -m bench.learned_order_residual --verify
python3 -B -m bench.learned_order_residual --task jellyfish/92807 --write candidate.py
python3 -B -m bench.learned_order_residual --task jellyfish/92807 --check-reviewed candidate.py
```

### Two package checks

After [grading](https://github.com/nazeeh111/Mosaic/commit/cff42e83370eb900dc099355494286df46117247),
take the first gain and the first loss of votes against **both** current
and adaptive in package and seed order. The [replay](learned_order_field.py)
substitutes the reconstructed function into its original module and
runs one upstream test module in a fresh interpreter. It includes
the original dependencies needed for those tests. Convertdate uses
a namespace package so its unrelated calendar initializers do not
require additional libraries. These are selected contrasts and give
no further estimate of the recovery rate.

* **Convertdate 92810.** The broken base and all 12 distinct worker
  variants failed three of eight Julian tests. A separate day-by-day
  walk over 1,461 dates found no correct date in any of those inputs.
  Votes restored the original on probe six. All eight tests and all
  dates passed. One worker's history already contained the three
  changes separately. Current and adaptive exhausted their budgets.
* **QRCode 92806.** Current and adaptive restored the original on
  probes five and seven using edits from two workers. Votes missed.
  The broken base and 10 of 11 worker variants passed all 29 upstream
  tests. The base got every one of 528 small binary matrices wrong
  under an independent count of solid two-by-two windows. The closest
  votes witness got 164 wrong. The restored code passed all 29 tests
  and all 528 matrices. Here the upstream suite alone would have
  accepted a broken implementation.

The [counts](results/learned-order-field.json.gz) include every input,
the reference and each method's selected answer or closest witness.
Answers and witnesses gave the same counts on a second run. The
separate check cost 17.88 CPU and 312.52 elapsed seconds. An earlier
run stopped during temporary directory cleanup after the first package,
adding 8.49 CPU and 135.83 elapsed seconds.

### Does the vocabulary reach real agent patches?

A separate [text scan](learned_order_archive.py) applies the existing
[archive filters](RECURRENCE.md) to 30 submission sets, omitting SymPy
and Redis while those projects had other ongoing studies. Of 425 issues,
374 had an eligible failed patch with reported application. Among
1,245 distinct patch texts, just one contained an aligned one-token
replacement from this reversible vocabulary with a single diff edit.
**Zero received a nonzero vote.** Including submissions with unknown
application gave 4,074 texts across 391 issues, two matches and one
nonzero vote. The scan took 1.97 CPU and 36.30 elapsed seconds.
No archived code ran. This narrow screen excludes edits embedded in
larger rewrites. It gives little reason to deploy this table as a
general agent patch prior.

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

Audit the published pair with no source downloads, then print the
availability and paired counts.

```sh
python3 -B -m bench.learned_order_check bench/results/learned-order-public.json.gz --check bench/results/learned-order-grade.json.gz
python3 -B -m bench.learned_order_report
```

For the optional module replays, use a separate interpreter with
pytest. This run used Python 3.13.2 and pytest 9.1.1. Review the pinned
archives before execution. For the text screen, prepare the existing
[expanded archive](EXPANSION.md). Only its fetch step is needed.

```sh
python3 -B -m bench.learned_order_field --pytest-python /path/to/pytest-env/bin/python
python3 -B -m bench.expand fetch
python3 -B -m bench.learned_order_archive
```
