# Recovering without a map from checks to files

## Which evidence supports a local experiment?

A passing test on a combined patch gives little guidance about which
edit was useful. Look for programs differing on one file. An outcome
change between them links that file to the check. Then try to disprove
that relationship. If any two programs with the same choices on that
file disagree, drop it immediately. This is a scheduling heuristic.
The proposed program still runs against the regular contract.

For each file, retain the measured choice that passes most linked
checks. If any are still missing, try an untested single edit, then
one compatible pair. Rank edits by how many different local versions
contain them. When some checks have never passed and their owners
are unknown, experiment on the other files in the same program.
Reconsider the relationships after each result. Limit the new method
to four proposals. Preserve the ordinary adaptive search as fallback.
Use `mosaic recover --method separate` to opt in.

### Protocol before the new set

Use nine [pinned library functions](learned_order_inputs.json) from
a previous single-function experiment. Restore all nine in one
controlled task. This is a simulation of repository maintenance.
The workers are deterministic local searches. A comparison of
current frontier models requires separate measurements.

* Shuffle the file order and the test order independently. Use numbered
  names. All approaches receive the same base and every unique worker
  snapshot, including abandoned attempts. Each worker sees 12 of 48
  public examples per file. Run the [walk](kernels.py) on all nine
  files in a random order, carrying its previous edits forward. Use
  four workers. Every worker starts a new file with its original fault.
* Flip one or two distinct operators on different lines per function
  using the same generator as prior controlled tests. Use both
  settings for each seed. We used 378001–378012 in development.
  A preliminary in-memory implementation found public passes on 9 of
  the 12 single-fault trials with four proposals. A simple, mapped
  index-order experiment tied it. No method passed a double-fault task.
  Treat the new seeds 381001–381012 as a separate comparison. File
  bodies, workers and examples are shared between these conditions.
* Compare individual selection, ordinary adaptive, paired, additive,
  whole, first passing file, mapped join, simple probes in index
  order with a map, mapped `separate` and automatic `separate`.
  Check each proposal against all nine groups of 48 examples and
  the first public example from each as a joint check. The joint
  check is redundant if all files pass. Charge failures and any
  unproductive fallback to the same four-proposal budget.
* Measure one additional condition on both seed sets. Split each of
  the nine checks into 48 named Boolean results for the same inputs.
  Compare ordinary adaptive and automatic `separate`. This changes
  the feedback available to both. A one-bit verdict can hide a useful
  edit when no single worker fixed both faults. Keep all checks in
  the receipt and require the exact same criteria for acceptance.
* Freeze responses before grading the selected programs against
  64 reserved examples per module. Also determine how many tasks
  contain the injected repair within the supplied edits by checking
  choices up to the known injection depth, after selection. This is
  a diagnostic, never a search hint. Alternative repairs may exist.
* Cost the generation and input collection once per method. Charge
  each method for all requested component tests once per unique
  file version and for its own planning. Report distinct programs,
  first public hits, confirmations, later rejection and unsuccessful
  searches. The real process cost of even identical tests depends on
  the harness and the task. Keep the [live launches](ISOLATION.md)
  separate from these in-memory measurements. The generator, search
  and grade make zero model calls.

## Before the reserved grade

The [48 public decision records](results/separation-search.json.gz)
have canonical digest
`214dd6352751647d3c9fbc7f27fb1ce8259dca3b50197827abaf7e631926c07f`.
The search code is pinned at `139de34`. Use only these programs for
the separate grade. A successful trial must replay all public decisions
from the input functions and check every selected program on 576
additional examples.

## Results

**The automatic search restored seven of eleven failed pools** with
one injected fault per file on the new seeds. Giving it each public
example separately restored eight. A simpler alternative supplied
with the true assignment of files to tests also restored eight. An
original program already passed on the twelfth seed. Every nominated
program passed all 576 reserved examples in the
[grade](results/separation-grade.json.gz). Repeated nominations of the
same tree share one grade.

| Method | Needs a map | After 1 / 2 / 4 new programs | Proposals | Component tests | Wall / CPU seconds |
| --- | --- | ---: | ---: | ---: | ---: |
| First working file | Yes | 4 / 4 / 4 | 4 | 1,403 | 17.02 / 0.58 |
| Whole | No | 0 / 0 / 0 | 44 | 1,420 | 31.32 / 1.10 |
| Additive | No | 0 / 0 / 0 | 44 | 1,597 | 77.30 / 2.45 |
| Paired | No | 1 / 2 / 4 | 37 | 1,409 | 45.55 / 1.46 |
| Adaptive | No | 0 / 1 / 4 | 40 | 1,413 | 77.72 / 2.55 |
| Scoped join | Yes | 4 / 4 / 4 | 32 | 1,409 | 62.19 / 1.95 |
| Index-order experiments | Yes | 6 / 8 / 8 | 22 | 1,423 | 34.57 / 1.18 |
| Separate with explicit scopes | Yes | 5 / 8 / 8 | 23 | 1,424 | 28.54 / 1.04 |
| Separate | No | 5 / 7 / 7 | 25 | 1,429 | 38.06 / 1.23 |
| Adaptive, per example | No | 0 / 1 / 2 | 42 | 1,426 | 166.20 / 5.18 |
| Separate, per example | No | 5 / 8 / 8 | 23 | 1,425 | 40.03 / 1.25 |

Seven successes out of eleven here measure reconstruction on these
generated inputs. Most of the work is simply retaining correct file
choices. The unmapped method found useful assignments without extra
calls. Input order still mattered on the first proposal. Dense answers
are an option when a runner already reports tests individually.
Reporting more answers did not consistently help the other methods.

**Every method missed all twelve new two-fault pools.** Five lacked
a known original component even after trying all supplied edits up to
the injection depth. The remaining seven had all original components
in reach. Across the twelve pools the best integrated scores summed
to 56 of 120 for automatic separation, 59 with scopes, and 29 for
adaptive. Copies could not be constructed for any. More passes are
useful for diagnosis but insufficient to accept a patch.

On the twelve single-fault development pools the automatic and mapped
experiments restored nine, simple copying and joining two, and ordinary
adaptive one. On the twelve development doubles all missed again.
The complete comparison therefore includes 24 negative two-fault
cases. The same nine functions appear on all seeds. Dependencies
between independent real projects were not tested.

Times in the table charge planning plus all unique file evaluations
requested by each policy on the eleven eligible tasks, including
initial attempts. Local evaluation times are shared across methods
with the same inputs. Constructing the new single-fault pools took
19.72 wall and 0.98 CPU seconds in total, including the already passing
one. The two-fault pools took 21.94 / 1.01. The two development groups
took 28.04 / 1.18 and 19.14 / 0.96. Physical measurements across all
48 pools including shared work totalled 2,339.14 / 69.21 for the
public search and 3,021.59 / 77.18 for regeneration, decision replay,
diagnosis and the grade. The corresponding outer driver timings were
2,387.65 / 71.12 and 3,055.59 / 78.28. Outer timings are author-reported.
Host load varied. Software setup, previous explorations and downloads
are outside these sums. No inference charges were incurred by the
search or the controlled workers. No currency estimate for hardware
is available.

### Reproduction

Run `python3 -B -m bench.verify_separation` to recalculate outcomes,
paired costs and rejected nominations from the recorded answers. The
checks use the standard library and need no repository downloads.
Use `--json` for all four conditions. The additional columns include
the best number of checks achieved per task, summed over the group.
The official selection is checked by digest.

For fresh execution use the [frozen driver](https://github.com/nazeeh111/Mosaic/tree/139de34571a277a91e76e5821df612c069a97be5),
Python 3.14.7 and the [nine pinned inputs](learned_order_inputs.json).
Review the inputs before running them. Use a fresh output directory.

```sh
python3 -B -m bench.separation search work/split
python3 -B -m bench.separation grade work/split --public work/split/separation-search.json.gz
```

The grade reconstructs the worker history and replays the nominal
programs from the public file measurements. On a current checkout use
`python3 -B -m bench.verify_separation --public work/split/separation-search.json.gz --grade work/split/separation-grade.json.gz`
to recount new timings. Keep the earlier unsuccessful searches.
