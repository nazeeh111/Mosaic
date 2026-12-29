# How much missing behavior fits in a patch budget?

This study measures **context**. A useful example is a previously measured
program that passes at least one check the current witness failed. Separate
examples can be incompatible. Neither a combined fix nor a better outcome for
the next agent follows from this score.

## Protocol fixed before sizing any patch

[Input identities and budgets](results/example-patches-inputs.json) pin
canonical report digests and SHA-256 file digests. Keep three panels separate.

* **Archive** takes the final 3,072-state Jekyll reader search and plain SymPy
  search. Earlier budgets of the same search do not count as separate trials.
* **Field** takes all five unresolved [field](DISTANCE.md) branches from three
  packages. These are controlled edits in real repositories.
* **Controlled** takes every unresolved decision in the 216 draws × 10
  policies of the [experience](EXPERIENCE.md) study. Use the recorded public
  traces and deterministic reconstruction of the Python functions. Draws and
  policies share inputs. These observations are correlated.

Keep misses with zero useful examples. Use the recorded witness or the same
nearest-program rule on public traces. Count distinct missing checks passed
by at least one selected valid, fully measured tree. Charge the UTF-8 bytes
of each Git patch from **that witness**, independently. Budgets per miss are
256, 1,024, 4,096 bytes and uncapped. Exclude metadata from the patch budget.

1. Take the current `examples.by_tree` in planner order, skipping patches
   too large for the remaining budget. This simulates attaching patches to
   the existing list of IDs.
2. Greedily choose the most new checks that fit, breaking ties by fewer
   bytes, fewer lost preserved checks and then smaller tree ID.
3. Greedily choose the most new checks per byte, then use the ties in step 2,
   including its preference for more new checks.
4. Optimize the covered union, then minimize total bytes, summed losses of
   preserved checks, number of examples and the tuple of sorted tree IDs.

Compare the production selection to an independent exact oracle. Report
coverage against all missing checks and the subset demonstrated by any
eligible tree, plus bytes and costs. Validate patches using Git and compare
the resulting files with their target trees. Exercise the live CLI on copies
of the archived and field reports with examples, at the uncapped equivalent.
The controlled panel uses recorded public outcomes, without new check runs.
Store digests, sizes and masks, never patch contents.

## Findings

The exact selector and most-new-checks greedy chose **identical programs
on all 4,728 decisions**, including empty selections. Both improved on
attaching the existing list of examples at some budgets. The smaller
patches sometimes sacrificed more checks. This comparison supports the
value of sizing patches. It found no advantage over that greedy rule on
these inputs.

### Archived searches and field runs

Of seven misses, three had any measured alternative for a missing check.
All alternatives in each positive case demonstrated the same set of
missing checks. With no cap, both greedy rules and exact selection agree.
The current column gives the bytes needed to send the old list as patches.

| Search | Useful trees | Checks demonstrated | Current bytes | Selected bytes | Lost checks, current → selected |
| --- | ---: | ---: | ---: | ---: | ---: |
| Jekyll reader | 120 | 1 | 3,126 | 2,302 | 1 → 1 |
| dateutil additive | 4 | 3 | 925 | 263 | 14 → 15 |
| dateutil distance | 1 | 5 | 303 | 303 | 32 → 32 |

No patch fit in 256 bytes. At 1,024 bytes both dateutil examples fit
their respective budgets. At 4,096 all three fit. Across both archive
misses 1 of 2 missing checks was demonstrated. Across all five field
misses just 8 of 160 were. SymPy, both batches runs and the humanize
run contributed zero examples.

### Controlled functions

Of 2,160 tables, 985 had a public pass. Of the remaining 1,175, only 523
had a useful example. Across them, other programs demonstrated 1,831
of 36,918 missing checks. Each cell gives **checks covered / patch bytes**
summed across misses. A check in two different tables counts twice.

| Budget per table | Current list | Most new checks | New checks per byte | Exact |
| ---: | ---: | ---: | ---: | ---: |
| 256 | 437 / 35,324 | 490 / 39,235 | 490 / 39,235 | 490 / 39,235 |
| 1,024 | 1,637 / 280,531 | 1,651 / 273,436 | 1,650 / 274,219 | 1,651 / 273,436 |
| 4,096 or uncapped | 1,831 / 376,979 | 1,831 / 370,064 | 1,831 / 370,915 | 1,831 / 370,064 |

At 256 bytes, exact selection sent 171 examples instead of 153. At 1,024
bytes it sent 718 instead of 716. Uncapped, both it and the current list
used 858 patches. Their summed losses were 10,654 and 10,178 respectively.
Each lost check counts once per selected example. This favors compact
demonstrations, which can be poor starting points for a fix.

## Verification and cost

The [input list](results/example-patches-inputs.json) and protocol were
sealed at `a632e37`. For each table the checker kept the cheapest patch
per identical gain set, resolving ties by loss and ID, then enumerated
every subset of those representatives. There were at most eight distinct
gain sets. Production returned a proved optimum matching enumeration for
every budget. Git independently applied all 1,105 distinct pairs of
witness and example files. A single batch gave each changed file a
different path, preserving hunk bytes. Every output matched its target.

Offline reconstruction, Git validation and comparison took 142.49 s wall
time and 5.61 s Python process CPU on a loaded host. The measured selection
loops used 5.66 ms CPU for scanning the already computed list, 12.63 ms
for most new checks, 32.23 ms for gains per byte and 28.07 ms for exact
selection across all budgets. These timings exclude patch preparation
and checking. No model or paid inference was used.

At `448b009` the CLI ran once per positive archive or field miss on a
fresh copy of its ledger. Set `--example-bytes` to the sum of candidate
sizes so every subset fits. In all three runs the witness and one selected
example reproduced the original public checks in six fresh evidence
rows. The selected program IDs and patch hashes matched the offline
results. The six check processes took 11.98 s wall time combined.

| CLI reproduction | Byte limit | Wall seconds | CPU seconds including children |
| --- | ---: | ---: | ---: |
| Jekyll reader | 350,686 | 63.60 | 3.09 |
| dateutil additive | 2,274 | 8.63 | 0.71 |
| dateutil distance | 303 | 8.11 | 0.68 |

Wall times include audit and dispatch. Single runs under contention
cannot establish latency improvements. These are incremental handoff
costs. Original searches and downstream worker costs are excluded.

## Reproduce

Run the comparison on the [source-free tables](results/example-patches.json.gz)
and check the [recorded totals and costs](results/example-patches-receipts.json).

```sh
python -m bench.example_patches
python -m unittest discover -s tests -p test_example_patches_study.py
```

Each table stores a witness ID, a missing-check bit mask, the current
example order and candidate IDs. Each candidate carries the gain mask,
byte size, loss count and patch SHA-256. A set bit denotes the check at
that position in the original order, starting at zero.

To rebuild the controlled programs from the pinned public kernels and
check their patches with Git, run `python -m bench.example_patches_inputs`.
This repeats worker generation using public examples and reads recorded
public verdicts for selection. No acceptance grades are used. Rebuilding
the other two panels requires local ledger copies with their original
repositories. Pass `--copies DIR` with a state directory for each
report key under `DIR`, updating command paths in the copied `next.json`
to refer to that copy. Reports and witness patches stay byte-identical.
The public packet alone verifies selection arithmetic, without attesting
to the private runs.
