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

## Result

In 216 ordered draws there were 167 different faulty source files.
Forty-four draws already contained a successful input. In the **172
failed pools**, memory recovered **101** (58.7%), versus **90** (52.3%)
for the existing adaptive search and **99** (57.6%) with the same search
guided by historical line frequency. All 101 were byte-for-byte equal
to the unmodified upstream function. The advantage over simple
frequency was small. That competitor used less CPU and elapsed time.

Compared with adaptive search, 18 episodes changed to success and
seven to failure. Counting only the first failed episode for each
different source gave 84, 74 and 83 recoveries respectively out of 152.
On the nine cold starts all three solved three. The 152 earlier
unsolved sources produced 474 votes. No private verdict entered a vote.

| Function | Failed pools | Adaptive | Line frequency | Failure memory |
| --- | ---: | ---: | ---: | ---: |
| Humanize file size | 16 | 15 | 13 | 16 |
| More Itertools windows | 20 | 17 | 15 | 18 |
| More Itertools batches | 23 | 9 | 12 | 14 |
| dateutil Easter | 24 | 8 | 12 | 10 |
| Werkzeug range | 12 | 12 | 12 | 12 |
| Slugify truncation | 8 | 8 | 8 | 8 |
| CPython RGB to HSV | 22 | 9 | 12 | 11 |
| CPython HSV to RGB | 23 | 10 | 12 | 11 |
| CPython YIQ to RGB | 24 | 2 | 3 | 1 |

Every arm paid for all four workers, original checks, failed attempts
and grading. Search time includes construction of the edit space.
Memory pays for generating its records and both history methods pay for
applying their advice. Times here sum the charges over all 216 episodes
including the 44 selections. Setup, the later independent replay and
record serialization are outside the table. Original generation and
recovery used zero model calls and zero inference dollars. CPU seconds
are process time. Wall time includes large host scheduling delays.
These timings do not predict a production speedup.

| Method | New | Miss | New on proposal 1 | Proposals | Search measurements | CPU s | Wall s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Select only | 0 | 172 | 0 | 0 | 3,163 | 6.72 | 175.00 |
| Whole unions | 15 | 157 | 1 | 1,320 | 4,483 | 7.53 | 186.17 |
| Consensus | 10 | 162 | 6 | 334 | 3,497 | 6.79 | 168.99 |
| Additive | 53 | 119 | 13 | 1,169 | 4,332 | 9.24 | 258.89 |
| Greedy | 68 | 104 | 6 | 1,135 | 4,298 | 7.24 | 188.11 |
| Crossover and mutation | 19 | 153 | 2 | 1,317 | 4,480 | 7.36 | 190.33 |
| Matched pairs | 90 | 82 | 21 | 974 | 4,137 | 7.26 | 187.95 |
| Adaptive | 90 | 82 | 19 | 976 | 4,139 | 9.01 | 252.05 |
| Prior line frequency | 99 | 73 | 11 | 1,059 | 4,222 | 8.43 | 211.63 |
| Failure memory | 101 | 71 | 28 | 905 | 4,068 | 8.59 | 232.21 |

No first public success was rejected by the second check. The prior
line-frequency arm saw recurring faults in the same functions. The
differences here do not establish that memory beats that alternative
on other repositories. This is evidence for testing an opt-in path.

## Reproduce

The [records](results/experience.jsonl.gz) contain every decision,
measured check mask, history digest and timing. The verifier reconstructs
worker snapshots as changed **lines** without the search planner or its
token alignment. It reevaluates the public outcomes and private acceptance,
recomputes teaching pairs and checks time order. It uses the same pinned
worker and example generator. This is an independent implementation of
the check, not a separate team's replication. An initial check assumed
every worker had five mutation sites. Truncation has four. We corrected
the verifier to check the actual site count and reran the full audit.
No search or charge was replaced.

Run the first command offline. The second loads the functions identified
by the pinned manifest. Inspect the inputs and run in an isolated environment.

```sh
python3 -B -m bench.verify_experience --summary
python3 -B -m bench.verify_experience
```

For a new timed study use search and driver revision `244eeb2` and a new
directory. On the current revision, point the verifier at that directory.

```sh
python3 -B -m bench.experience --out work/replicate
python3 -B -m bench.verify_experience --pack work/replicate --file work/replay.jsonl.gz
```
