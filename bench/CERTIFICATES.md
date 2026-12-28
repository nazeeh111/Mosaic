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

### Live diagnostic chosen after the replay

Only Requests 1142 and 5414 and SymPy 14248 showed any savings in
the primary panel. SymPy alone accounted for 3,472 of the 3,629
avoided individual commands. Test all three. The objective is to
check the mechanism in operation on **selected favorable splits**.
The sample cannot estimate savings on new tasks.

Use the exact base and every submitted tree from each original pool,
with no new proposals. This isolates the diagnosis algorithm from
candidate ranking. Retain test order with numeric prefixes, run one
check per process, and take the split with the largest simulated
reduction on those inputs, breaking ties by lowest early bit mask.
Use 10, 5 and 57 respectively. Each split runs v0.1.0, the revision,
the revision and v0.1.0 in that order. Work in fresh task directories.
Require zero recovery calls to models, a full nearest witness, two
fresh confirmations, a replayable report and agreement with the
original observed check bits. These are unresolved searches on
purpose. Include test processes, setup, wall and child CPU time.

## Results on recorded programs

[Machine-readable results](results/certificates.json) ·
[Replay and independent subset checks](certificate_study.py)

The strongest effect came from **changing which explanation to prove**.
Grouping equivalent checks saved no test commands by itself. It did
establish ten minimum claims on complete controlled tables that the old
routine left open. The earlier choices were already minimal on these ten
traces. The difference was the ability to justify that fact.

| Observation | Real issues | Controlled functions |
| --- | ---: | ---: |
| Problems or functions | 14 | 9 |
| Search traces before varying the split | 86 | 2,160 |
| Traces with a split | 3,300 | 8,640 |
| With a public pass / without | 1,796 / 1,504 | 3,940 / 4,700 |
| Fewer / equal / more commands | 248 / 3,052 / 0 | 404 / 8,236 / 0 |
| All deferred commands if measured eagerly | 156,518 | 5,877,936 |
| Deferred commands with the original rule | 115,082 | 3,812,076 |
| Deferred commands with both bounds | 111,453 | 3,669,372 |
| Batches completing a nearest witness, both methods | 19,470 | 87,718 |
| Batches resolving a conflict, original → revised | 2,059 → 633 | 4,513 → 549 |
| Planning CPU seconds, original → revised | 0.157 → 0.114 | 3.501 → 0.570 |
| Planning wall seconds, original → revised | 1.93 → 0.89 | 46.37 → 8.82 |

The number of resolved issues did not change. Including the early checks,
simulated individual commands fell from 271,600 to 267,971 on the real
issue tables (1.34%). Only three issues contributed. Requests 1142 saved
20, Requests 5414 saved 137 and SymPy 14248 saved 3,472. The other eleven
showed **no savings**. On the original one-early-check splits alone,
the difference was 45 late commands out of 20,499. On the controlled
tables, including early checks, counts fell from 5,771,388 to 5,628,684.
The new rule proved every minimum in this sample, including 40 previously
unproved conclusions across the four splits per controlled trace.

A command here means evaluating a single check in a fixed outcome table.
Most source runs used a single batch. We did not re-execute hundreds of
thousands of test processes. The planner timings cover the decision loop,
including replaying requested values, without worker execution, validation
or startup. Host contention and the fixed order of measuring policies
limit their interpretation. All command counts include unresolved searches.

### Reproduce

Check the historical panel offline with

```sh
python3 -B -m unittest discover -s tests -p test_certificates.py -v
```

To rerun both panels use a full Git clone containing
[the controlled comparison](https://github.com/nazeeh111/Mosaic/tree/cbb6a92add20c71500e549ac84c492355465b6ea).
The driver reads only its compressed results by immutable Git revision,
checks the file digest, and runs the experiment with the current code.
A shallow checkout can instead use `--file` with the same compressed file.

```sh
mkdir -p work
python3 -B -m bench.certificate_study --out work/decisions.json
```

Use a fresh output path. Compare `decisions` in each panel to the
published file. It hashes the per-trace split, requests, chosen program,
conflict and minimum flag in deterministic order. Timings can vary.

## Results from twelve live commands

[All twelve reports in compact form](results/certificate-live.json)
include command order, row identities, confirmed and skipped tests,
the actual witness, the conflict with deletion witnesses and charges.
Each invocation used its own ledger and source materializations. Each
program's measured outcomes agreed with the archived public verdicts.
All twelve attempts ended unresolved, confirmed their witness twice
and passed offline audit. These are small, favorable diagnostics
selected after the table replay.

| Issue | Processes per run, prior → revised | Mean wall seconds | Mean CPU seconds |
| --- | ---: | ---: | ---: |
| Requests 1142 | 28 → 26 | 176.4 → 255.0 | 23.64 → 22.42 |
| Requests 5414 | 34 → 32 | 77.7 → 76.9 | 20.45 → 19.91 |
| SymPy 14248 | 91 → 79 | 1,356.7 → 821.4 | 255.15 → 210.84 |

Times cover the actual recovery command including its children,
confirmations and bookkeeping. Setup and independent audit charges are
separate in the file. All twelve used zero model calls during recovery.
Original model dollars and elapsed time are unavailable. Across two
repetitions of each issue the process count fell from 306 to 274.
Both revised 1142 executions were slower than either original despite
needing two fewer processes. The SymPy run started under substantially
heavier host load than later measurements. A small repeated comparison
cannot establish a general latency effect.

All methods picked the same closest source on each issue. On SymPy,
the original selected a string product check that needed extra
measurements. A pretty-printing product check already failed on every
remaining version. Switching to that equally small conflict saved four
batches of three checks, while the actual next task still named all
four failures of the best version. Both Requests issues needed a pair
of checks to explain the conflict. Neither method claimed that a
satisfying patch was impossible beyond the measured candidates.

For a new run, prepare the pinned archived sources and dependencies
using [the experiment guide](README.md#reproduce). Inspect the original
patches and use an isolated environment. Use the original v0.1.0 checkout
as the control with a clean original source tree. The revised runtime
used [6b2fa14](https://github.com/nazeeh111/Mosaic/tree/6b2fa14).
The wrapper names each individual check in the original order and
creates local Git commits from the pinned package sources.

```sh
git clone --depth 1 --branch v0.1.0 https://github.com/nazeeh111/Mosaic.git work/control
python3 -B -m bench.certificate_live --original work/control
```

Recheck with `python3 -B -m unittest discover -s tests -p test_certificates.py`.
Completed summaries are under `certificates/<issue>/summary.json` in
the data directory. A partial run requires inspection before another
attempt. Use a fresh `--root` for a separate measurement.
