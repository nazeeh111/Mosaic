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

## What passed the extra checks

All public nominations passed the [64 reserved examples per module](results/isolation-checks.json.gz).
This includes the five input selections. For example, four workers in
the first twelve-module case left 284 checkpoints and 233 distinct
programs. None passed. The joined result passed all 768 extra examples.
Choosing the first passing version of each module produced the same
bytes. The live trial measures process costs separately.

| Modules | Failed pools | Scoped + adaptive | First passing file | Paired | Ordinary adaptive |
| --- | ---: | ---: | ---: | ---: | ---: |
| 3 | 7 | 3 | 2 | 3 | 1 |
| 6 | 12 | 5 | 5 | 1 | 1 |
| 12 | 12 | 6 | 6 | 0 | 0 |
| Total | 31 | 14 | 13 | 4 | 2 |

The scoped arm tried one new program per failed pool. It missed
**17 of 31**. First-file copying could construct a proposal on 13
pools and abstained on 18. It matched the exact scoped answer in every
one of those 13. One additional three-module result came from ordinary
search after no complete join was available. Selection, whole-program
union, additive, random and greedy made no new recovery at this cap.
Seventeen of the 18 pools lacking a passing component remained unresolved.

The 36 tasks reuse the same functions and include 4,869 distinct non-base
input programs counted within each task. The generator exposes a single
fault per file and the task contract identifies the file for each local
requirement. Production users may lack either advantage. These results
support the utility of a declared decomposition on this workload. There
is no substantial advantage over the simple copying baseline here.

### In-memory charges

Each row charges planning and every distinct component evaluation
requested by that strategy, including all base and worker versions
and any new proposal. A single invocation checks 48 examples. All
arms except copying constructed an edit space, even selection. Copying
used the module table directly. Planning here predates the
[later construction optimization](PLANNING.md).

| Method | Proposals | Component evaluations | Elapsed seconds | CPU seconds |
| --- | ---: | ---: | ---: | ---: |
| Selection | 0 | 3,507 | 468.1 | 17.10 |
| Adaptive | 31 | 3,510 | 510.4 | 18.01 |
| Paired | 31 | 3,510 | 485.9 | 17.21 |
| Greedy | 31 | 3,519 | 475.9 | 17.12 |
| Whole union | 31 | 3,525 | 452.0 | 16.46 |
| Random | 31 | 3,717 | 470.5 | 17.03 |
| Additive | 31 | 3,706 | 519.6 | 18.35 |
| Scoped + adaptive | 31 | 3,509 | 459.4 | 17.42 |
| First passing file | 13 | 3,507 | 70.9 | 2.75 |

Actual shared stages including setup and generation took 3,641.20
elapsed and 132.18 CPU seconds. Of those, generating the attempts
took 59.27 elapsed and 2.62 CPU seconds. Regenerating the inputs and
checking reserved answers took another 190.02 elapsed and 6.25 CPU
seconds. These are measured blocks within the scripts. Wall time was
strongly affected by concurrent work. The experiment used no inference,
network services or paid workers. Machine prices were unavailable.

### Reproduction

Run `python3 -B -m bench.verify_isolation` from the checkout with Python
3.11 or newer. It derives **every** public pass from individual example
masks, recounts file choices, reserved examples, misses and timing, and
checks the public seal. No external code runs in that command.

For new measurements, use a separate checkout at the
[frozen search revision](https://github.com/nazeeh111/Mosaic/tree/e9f072556b6d4dca7c622dfeba33dc884583258e)
with Python 3.14.7. Review the function sources and [protocol](CONTROLLED.md)
and use isolation. The generator reads the files listed in
`kernels.json` under `$MOSAIC_BENCH_DATA/kernels`, fetching absent
sources by their pinned digests. Use a new output directory.

```sh
python3 -B -m bench.isolation_search search work/group-search
# The grading driver reads the public seal from this disposable checkout.
cp -n work/group-search/isolation-search.json.gz bench/results/
python3 -B -m bench.isolation_search grade work/group-search
```

The commands retain source in the private directory. Compare per-program
hashes, choices and example masks. Timings and digests that include
timings will change.

## First live run on the twelve-module task

Scoped reuse saved **2,644 executions** and produced the same edit
sequence, pass vectors and final Git tree as the same search without
reuse. Each arm started from a new ledger. The 233 distinct programs,
base and single additional proposal were the same for those two arms.
Both reapplied their Git patch for two fresh confirmations. Both passed
the 768 reserved examples. The [recorded trial](results/isolation-live.json.gz)
includes attempted programs, decisions, missing answers and costs.

| Execution | Result after one proposal | Processes | Recovery wall / CPU seconds | Load, recovery and audit wall / CPU seconds |
| --- | --- | ---: | ---: | ---: |
| Scoped reuse | Recovered | 192 | 199.45 / 17.67 | 233.23 / 19.84 |
| Same scoped task without reuse | Recovered | 2,836 | 2,821.54 / 229.33 | 2,855.15 / 230.95 |
| One batch per program | Miss | 236 | 402.51 / 28.08 | 440.96 / 29.81 |
| All individual commands deferred | Miss | 1,736 | 1,566.06 / 143.52 | 1,662.23 / 147.78 |

The controlled ablation gives 93.23% fewer processes and a **12.24×
elapsed speedup** including ledger import and audit. The corresponding
CPU ratio is 11.64×. This comparison holds the task and search fixed.
It measures the value of not repeating identical component tests. The
other two methods have different feedback and chose different programs.
The batch result also shows the value of combining cheap tests when
the project allows it. A single program can test many things at once.

The twelve components have deliberate separation, many repeated file
versions and cheap deterministic tests. Direct first-file copying found
the same answer in memory. The elapsed ratio is specific to this
replay, not an advantage over every alternative or a model-level score.

The first order was shared, batch, ordered, cold. The host was busy.
Kernel setup, generating the workers and preparing Git took another
1.92, 2.23 and 2.05 elapsed seconds respectively. Their CPU costs were
0.12, 0.08 and 0.22 seconds. Calibration used separate processes.
Reserved examples were charged in the full in-memory comparison.
There were zero model calls. Original generation and calibration were
shared across arms. We started a reverse-order repeat on the same host
after seeing this first result. Keep both results.

To run the actual harness and checks on the same input, use Python
3.14.7 and the [live revision](https://github.com/nazeeh111/Mosaic/tree/4083618bc02731e7e88f1640bf0cec2fe93a86c1).
The script writes a sample Git repository and private ledgers. Review
the functions before execution. Each arm expects a new ledger.

```sh
python3 -B -m bench.isolation_trial prepare work/modular
for arm in shared batch ordered cold
do
  python3 -B -m bench.isolation_trial "$arm" work/modular || exit 1
done
```

Run `python3 -B -m bench.verify_isolation` from the current checkout
to check the published result offline. It derives executed command
counts from the per-tree traces and the number of shared checks. The
complete raw ledgers remain local.

## Reverse order

In the [repeat](results/isolation-reverse.json.gz) we ran cold, ordered,
batch and shared. All four traces, winners, confirmations, held checks,
process counts and reuse counts matched their first runs. The verifier
compares every field apart from timings and run-specific report IDs.

| Method | Decision | Processes | Search wall / CPU seconds | Import + search + audit wall / CPU seconds |
| --- | --- | ---: | ---: | ---: |
| Same scoped task without reuse | Recovered | 2,836 | 4,400.56 / 286.00 | 4,424.54 / 287.91 |
| All individual commands deferred | Miss | 1,736 | 1,555.17 / 157.72 | 1,615.21 / 161.93 |
| One batch per program | Miss | 236 | 297.22 / 28.19 | 322.52 / 29.93 |
| Scoped reuse | Recovered | 192 | 183.42 / 19.23 | 215.20 / 21.75 |

The matched ratio was 20.56× elapsed and 13.24× CPU, versus 12.24×
and 11.64× in the original order. The unchanged count of 2,644 avoided
processes is the most portable measurement. Kernel preparation, generation
and the shared fixture took 2.76, 2.85 and 4.78 further elapsed seconds,
or 0.17, 0.11 and 0.31 CPU seconds. As above, the timings exclude the
common calibration and reserved checks. The repeated trial reuses the
same inputs and reserved scores. It is a timing control on one machine,
not an independent sample of repair tasks.
