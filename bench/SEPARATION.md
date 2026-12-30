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
