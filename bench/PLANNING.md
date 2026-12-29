# How much work does a trajectory repeat?

A profile of the first [12-module replay](ISOLATION.md) showed the
binding detector repeatedly parsing the same Python files. A worker
can try another change to the reader while the writer remains intact.
A file at each checkpoint needs an origin, even when its contents
match an earlier version. It does not need another identical diff.

The candidate indexes versions by path and exact text for one edit
space. It aligns each changed version once. It parses provider names
only if a changed span can contain a binding recognized by the earlier
matcher. A fast rejection here affects ranking hints only. Original
snapshots, dependencies, fragment boundaries, duplicates, conflicts
and patch bytes must remain intact. Make the random fallback list
only on demand, before the first ordinary proposal. Consuming random
numbers later in a proposal would change a seeded experiment.

## Timing plan

These are engineering measurements on exposed inputs. Preliminary
single runs on the 233-program history suggested a substantial saving
in construction. Test that history and all fourteen original historical
and transfer pools. Include null or negative results. Compare against
[the parent](https://github.com/nazeeh111/Mosaic/commit/b7c3043176ebd03a1ea26bc9ce412a6c81be5be7)
and the same parent with a simple per-construction cache of alignment
and name extraction. Run all six orders of the three implementations
in the same process after one untimed preparation and correctness pass.

For each original pool, charge construction of an edit space and
reconstruction of the original inputs as performed by the constructor.
Compare all coordinates, dependencies, masks and rendered identities
with the parent on every repetition. Combine the historical data by
summing paired round costs before taking medians. Also report individual
pools. Keep the artificial trajectory separate. Replay its scoped and
batched decisions at a one-proposal budget on recorded answers. Check
the actual source identity and role at every step, the decision reasons,
the winner and the residual. Measure construction and the complete
planning loop separately.

Use elapsed and process CPU seconds. Test execution, model inference,
archive loading, final confirmation, ledger writes, building the input
records, and comparisons made after stopping the timer are outside
this microbenchmark. Never translate these ratios to end-to-end
latency or to a model success rate. The [live trial](ISOLATION.md)
charges the processes separately. An exact hit on a planning speed
target would say nothing about tasks that do not repeat their inputs.

## Measured results

All three implementations produced the same edit-space identity on
14 historical issues and both planning paths on the long trajectory.
Both paths reproduced the complete sequence of proposals, answers and
decisions. The [measurements](results/planning.json.gz) retain each
timing order and separate the warm-up.

| Workload | Parent CPU s | Simple cache CPU s | New CPU s | Parent / new | Simple cache / new |
| --- | ---: | ---: | ---: | ---: | ---: |
| Construction, 110 inputs across 14 issues | 4.075 | 4.087 | 3.285 | 1.24× | 1.24× |
| Construction, 233 inputs with scoped checks | 0.963 | 0.150 | 0.040 | 24.07× | 3.75× |
| Construction, same inputs with batch checks | 0.980 | 0.152 | 0.036 | 26.99× | 4.20× |
| Full scoped planning replay | 1.080 | 0.265 | 0.120 | 9.01× | 2.21× |
| Full batch planning replay | 1.147 | 0.332 | 0.189 | 6.06× | 1.75× |

Work repeated far more often in the controlled history than in ordinary
submissions. The two construction measurements for 233 programs use the
same input set. They illustrate run variation. A simple cache captured
much of the benefit there. Across the 14 historical issues construction
used 19.4% less CPU than the parent and 19.6% less than simple caching.
All fourteen improved in median CPU time against the parent.

Per-task median CPU times in milliseconds follow. The sum of medians
can differ from the median of paired sums.

| Issue | Programs | Parent | Simple cache | New |
| --- | ---: | ---: | ---: | ---: |
| 10999 | 2 | 6.26 | 6.17 | 0.82 |
| 11206 | 10 | 53.29 | 55.91 | 45.27 |
| 1142 | 6 | 164.96 | 168.39 | 94.06 |
| 12406 | 10 | 505.50 | 502.87 | 362.17 |
| 14248 | 10 | 1762.16 | 1732.63 | 1492.14 |
| 14315 | 12 | 24.69 | 23.80 | 16.86 |
| 14531 | 5 | 174.79 | 171.41 | 153.34 |
| 14631 | 14 | 518.43 | 525.68 | 483.83 |
| 16597 | 7 | 119.79 | 117.64 | 77.07 |
| 17139 | 3 | 182.31 | 182.08 | 51.04 |
| 17655 | 5 | 158.05 | 160.40 | 147.73 |
| 1921 | 6 | 87.61 | 90.90 | 76.69 |
| 19783 | 10 | 114.49 | 114.25 | 97.52 |
| 5414 | 10 | 224.54 | 218.91 | 192.98 |

Construction across the historical issues took median elapsed times
of 122.12, 118.62 and 99.07 seconds respectively on the shared host.
The new code lost to simple caching in elapsed time on 14531 and 19783.
The scoped planning replay took 33.24, 7.87 and 3.91 seconds.
The batch replay took 35.97, 10.72 and 6.04. These ratios exclude
the cost of executing a checker. The [live comparison](ISOLATION.md#first-live-run-on-the-twelve-module-task)
used the pre-optimization implementation. Do not multiply these ratios.

### Reproduce

Run `python3 -B -m bench.verify_planning` to check the rosters, order
balance and time summaries offline. Testing decision equivalence again
requires executing both planning libraries with the pinned source
inputs. The driver computes a fresh identity on every run and stops at
the first mismatch.

Use a complete Git history, Python 3.14.7 and the [historical input
setup](README.md) for the 17 submission archives, fourteen source
checkouts and controlled functions. Review both libraries and kernel
fixtures before running. No submitted patches execute. The entire
measurement script including preparation, validation and warm-ups
used 3,521.49 elapsed and 139.16 CPU seconds.

```sh
D=$(mktemp -d)
mkdir "$D/old" "$D/new"
git archive b7c3043176ebd03a1ea26bc9ce412a6c81be5be7 mosaic | tar -x -C "$D/old"
git archive d1d9316c790f14da5a8fecaa5939742b4525844f mosaic | tar -x -C "$D/new"
python3 -B -m bench.planning "$D/measured" --parent "$D/old" --candidate "$D/new"
python3 -B -m bench.verify_planning --file "$D/measured/planning.json.gz"
```
