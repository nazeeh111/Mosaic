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

## What changed

[The four simulations](results/cells.json) agree on which searches
solved the task. Each miss produced a fully measured nearest program,
a conflict of minimum size under an independent exhaustive check on
the complete table, and a measured witness for each one-check deletion.
Each row below aggregates related replays. The 3,300 real-issue rows
come from **14 issues**, not 3,300 independent problems.

| Panel | Replays | Misses | All tests | Row | Ordered | Frequency | Targeted |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Real issue traces | 3,300 | 1,504 | 313,036 | 261,447 | 236,194 | 230,438 | 230,438 |
| Larger Django gates | 10 | 10 | 16,175 | 2,628 | 2,628 | 2,628 | 2,628 |
| Controlled functions | 8,640 | 4,700 | 7,837,248 | 5,616,781 | 4,659,942 | 4,502,995 | 4,502,995 |

The primary reduction is 31,009 simulated commands, **11.86%**. Six
issues improved. SymPy 14248 contributed 29,446 of the savings. Omitting
it leaves 99,619 versus 98,056 commands, a 1.57% reduction. Among all
3,300 replays, 1,216 improved on row completion and none used more tests.
Against ordered execution 689 improved and **nine regressed**. For
example, the adaptive Requests 1142 trace with only the first check
early used three more commands. On the controlled panel targeted beat
ordered in 3,772 replays and lost 99. Frequency and targeted tied on
command count in every replay on every panel. These data give no
evidence of an average gain from restricting the choice to members of
a conflict.

The larger panel kept 119 versions. The original controls for 11477 and
13212 were unscored, and 16263 lacked a complete verdict on one input.
All four methods already reached the lower bound of 1,101 extra checks.
The real issue traces needed 44,312 beyond the initial 186,126, against
a lower bound of 42,708. The controlled panel needed 2,065,729 against
2,053,288. An oracle finding failures first might reach the lower bound.
A real scheduler might have to do more work to find them or to prove a
conflict.

### Costs and limits

| Panel | Row CPU s | Ordered CPU s | Frequency CPU s | Targeted CPU s |
| --- | ---: | ---: | ---: | ---: |
| Real issue traces | 0.152 | 0.299 | 0.361 | 0.355 |
| Larger Django gates | 0.001 | 0.005 | 0.058 | 0.059 |
| Controlled functions | 0.839 | 25.097 | 28.533 | 28.420 |

These values measure the replay decision loops on a shared host. The
[records](results/cells.json) include elapsed time. They exclude loading
the tables and checking the answer against the complete table. The
simulator executed no test subprocesses and called no model. A saving
in simulated commands need not save time. The controlled panel consumed
substantially more scheduling CPU. A batch runner may offer no savings
at all. The production scheduler can finish a mandatory witness at once.
An independent replay using that implementation matched the targeted
totals on all fourteen real issues.

### Reproduce the simulations

From the repository root, use a fresh output directory.

```sh
python3 -B -m bench.cells --out work/cells-new
python3 -B -m unittest discover -s tests -p test_selective.py -v
```

The three output files correspond to the three keys in
[the archive](results/cells.json). Compare `orders` for a digest of the
program, conflict, optimality flag and sequence of requested commands
for each policy. Compare the per-case counts, first losses and listed
omissions directly. CPU and elapsed times vary. The fast tests reproduce
the two real panels and check the controlled totals. The full simulation
also replays the 8,640 controlled traces.

### Twelve live CLI searches

The [recorded observations](results/cells-live.json) cover three archived
issues. Each run used a fresh ledger, a zero-proposal budget and two
full confirmations of the closest measured program. Each input was a
distinct archived submission. The clock includes CLI startup and search.
Every check used its own process. The order within each issue was row,
targeted, targeted, row. All twelve searches remained unsuccessful.
All twelve audits replayed the decisions. Both versions chose the same
witness, preserved checks, missing checks and minimum conflict in every
pair.

| Issue | Row processes | Targeted processes | Mean row wall s | Mean targeted wall s | Mean row CPU s | Mean targeted CPU s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Requests 1142 | 26 | 26 | 448.6 | 405.3 | 26.1 | 25.6 |
| Requests 5414 | 32 | 32 | 329.1 | 337.5 | 22.1 | 22.1 |
| SymPy 14248 | 79 | 69 | 3,547.2 | 3,127.7 | 246.6 | 256.2 |

The process counts are per run. With both repetitions the total fell
from 274 to 254. All twenty avoided commands came from one issue.
CLI wall time summed to 8,649.7 versus 7,741.1 seconds. CPU time
**increased** from 589.7 to 607.8 seconds. On SymPy the two targeted
runs alone took 3,939.8 and 2,315.5 seconds. These measurements reflect
large changes in load on a shared host. They do not establish a speedup.

Shared setup cost 70.7 seconds. Ledger setup added 18.1 versus 14.9
seconds. Separate offline audits took another 215.5 versus 126.1
seconds. No recovery used a model. Total dollars including original
agent inference are unknown. These splits were selected during the
[earlier study](CERTIFICATES.md) and cover a small, familiar sample.

Follow the [native setup](README.md#reproduce) with the same input
archives. In clean local clones at `ae66de6` (row) and `324a0b1`
(targeted), run from the latter clone. Use absolute paths to a prepared
data directory and the other clone.

```sh
export MOSAIC_BENCH_DATA=/absolute/path/to/prepared-data
python3 -B -m bench.certificate_live --original /absolute/path/to/row-clone \
  --selective 1142 5414 14248
python3 -B -m unittest discover -s tests -p test_certificates.py -v
```

Run the offline test command on current main to verify both archived
comparisons. It recomputes the number of actual commands between
successive observations of a program and checks the witness and
conflict against complete outcomes.
