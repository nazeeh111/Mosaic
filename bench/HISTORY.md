# Does recovery survive an interruption?

A shorter run can be a useful first attempt only if starting again
keeps its progress. We tried `mosaic rescue` on a 216-commit Git fixture
and found a bug. Eight new proposals followed by 16 missed the patch
that 24 proposals found in one run.

The earlier planner used its spending counter to decide when to switch
from the first four experiments to [splitting ambiguous changes](LOCATING.md).
A cached proposal spent zero budget, so restarting could repeat that first
phase far beyond the intended four programs. The corrected planner
tracks how many distinct proposals it considered separately from how
many new executions it owes. Previous reports still replay the earlier
policy.

## One real Git history built from controlled trials

After the [nine-library study](LOCATING.md#results), select seed 384011.
Its successful program arrived on proposal 24, exactly the CLI default.
This is an integration check on a known success. The fixture turns
the same four simulated workers into four branches of 54 commits. The
test suite uses the original 48 public examples per library, in nine
checks and one joint check. No isolation map is passed to Mosaic.

Git contained 178 distinct trees including the base. The first run
checked all 178 and proposed 24 more. **All 202 tree identities, in
order, and all their verdicts matched the earlier study.** The only
passing tree restored the nine original functions byte for byte. It
was absent from the worker history. No single worker had contributed
all its retained edits. The patch applied locally and matched the
previous [reserved grade](results/locating-grade.json.gz) of 576 passes.
No new reserved examples were used.

| Trace | New proposals | Cache hits | Test processes | Outcome | Outer wall / CPU seconds |
| --- | ---: | ---: | ---: | --- | ---: |
| Full run | 24 | 0 | 204 | Recovered on 24 | 782.08 / 47.75 |
| Reopen it with zero budget | 0 | 178 | 3 | Same patch | 56.58 / 3.55 |
| Earlier planner, first run | 8 | 0 | 188 | Miss | 757.79 / 41.50 |
| Earlier planner, resume | 16 | 184 | 19 | Diverged on the seventh proposal, miss | 111.26 / 6.97 |
| Upgrade that ledger and continue | 16 | 196 | 19 | Same patch on 5, then 11 deletion trials | 103.12 / 6.75 |
| Fixed planner, clean first run | 8 | 0 | 188 | Miss | 858.16 / 44.57 |
| Fixed planner, clean resume | 16 | 185 | 19 | Same trace and patch on 16 | 124.89 / 6.94 |

The fixed repeat used a new directory with the same base, branches and
tests. The resumed trace matched the uninterrupted trace even though
the completed phases used different remaining budgets. This result
covers the ordinary rescue policy with fixed inputs. Policies that
allocate a fraction of a budget to a subroutine need separate study.

Every invocation ran discovery once in addition to the reported tests.
The test count includes a fresh base and two fresh confirmations of
the winner or closest failure. Cache hits are observations served
without a new execution. The outer times include the CLI process,
discovery, recovery, its audit and exit. For example the full run spent
745.42 seconds on tests and 3.99 on discovery. The histories took
11.71 seconds to generate in the first fixture. Host load was high and
variable. Recovery used zero inference. Hardware costs are unpriced.

## Reading history

Previously Mosaic launched Git separately to enumerate each delta,
resolve the commit, list the tree and read its contents. It now reads
first-parent deltas in one batch per branch, validates sizes, reads
each distinct changed blob once and reconstructs the intermediate trees
in order. An empty commit, deletion or reversion still has its own
identity. An explicit task still reads only its permitted source blobs.

| Preparation only | Git calls | Wall seconds | CPU seconds |
| --- | ---: | ---: | ---: |
| Earlier implementation | 875 | 349.35 | 40.81 |
| Batched | 17 | 5.89 | 0.82 |
| Batched again | 17 | 4.65 | 0.82 |
| Earlier implementation again | 875 | 277.92 | 41.30 |
| Final shared implementation | 17 | 9.59 | 0.86 |

Every import produced the same digest over run IDs, commit labels and
file contents. The first two batches and the full CLI run used the
initial rescue implementation of batching. The last timing followed
sharing that implementation with `ingest --branch` and checking
submodule changes explicitly. The interrupted runs used the shared
version. These are timings of one import phase on one host. Testing
still dominated the full run.

## Reproduce

`python3 -B -m bench.verify_history` reads the [compact records](results/history-replay.json.gz)
offline. It compares the full trace to the prior observations, checks
the divergence and the corrected replay, charges misses and verifies
the cache and process counts. The old divergent branch and deletion
proposals can include programs absent from the original study. Their
verdicts require the live fixture to reproduce.

For a live run use Python 3.14.7, Git, a fresh directory and the
[nine reviewed inputs](learned_order_inputs.json). This builds a local
test project containing upstream functions. Do not publish its contents.

```sh
python3 -B -m bench.history_replay create work/replay
python3 -B -m bench.history_replay collect work/replay
python3 -B -m bench.history_replay live work/replay --budget 8 --record work/eight.json
python3 -B -m bench.history_replay live work/replay --budget 16 --record work/sixteen.json
```

Run in another new directory with a single `--budget 24` to compare.
Use `03ef63c` for the earlier resume behavior and `1a5b8dd` for the fix.
For the old importer use a checkout of `8f50b83` with only
`bench/history_replay.py` copied from `03ef63c`. Keep all runs on the
same machine with the same fixture and record the order. These are
controlled integration results, not estimates of frontier model performance.
