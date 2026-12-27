# Historical cohort and frozen analysis

The ten cases were chosen by inspection for local replay feasibility and
variation in the failure patterns, with partial knowledge of upstream tests.
Django 14315 was also a published motivating example for PatchFusion. Treat
this as an exploratory study. There is no claim that these issues represent
random software work or a hidden benchmark.

Django 14315 and SymPy 19783 are development cases. A pilot used a 90 second
per-process limit. Compatibility fixes use Python 3.9 for older packages,
omit the data argument when testing an empty Requests body, and give a
process 300 seconds. Check both base and upstream solution before scoring.
The eight remaining cases are a transfer check after development with the
same public source filters. A separate controlled split tests policy learning.

Use the 17 contributors in sources.json. Read the archived results. Exclude a
reported pass, invalid or missing generation, duplicate instance ID, empty
patch, patch above 12,000 characters, files outside the declared source list,
or a failed Git application. Never peel off test or reproduction scripts.
Replay all eligible inputs and count identical content once. Restriction to
failed runs answers a conditional reuse question. It confers no advantage
over generating a new portfolio from scratch.

Compare adaptive, frozen initial evidence, compatible whole submissions,
repeated edit support, sparse-first enumeration, seeded random exploration,
greedy local changes, crossover plus mutation, and adaptive without nested
inversions. Use seed 378 and a cap of 12 additional distinct proposals. Charge
the base and the same full input pool to each. Search sees the public probes
only. Seal proposals for all methods before scoring with the separate oracle.
Never feed a failed oracle decision back into the same study.

A success needs both stages. A new recovery also needs every individually
replayed input to fail the independent gate. Record failures, budget exhaustion,
selected originals and gate rejections. Cost accounting must separate observed
shared work from per-method charges. Count actual interpreter CPU, elapsed
test time, planning and independent replay separately. Retain unknown model
costs and generation latency as missing. Do not compare scores with official
containerized runs. Run all gates locally, without an API.

## Grader repair

The original native oracle could not import three syntactically invalid
agent submissions in Requests 1921 and SymPy 14531. Their invalid Python
was reproducible with the built-in compiler. The revised gate compiles
only declared source files in the target interpreter. It records a syntax
failure as a build rejection with zero executed tests. Environment errors
and timeouts remain indeterminate. Keep the submissions, methods, seed,
budget, sealed candidate hashes and failing controls unchanged.

## Production replay

After the exploratory study, repeat the ten issues on the revised search
using fresh native measurements. Compare adaptive, matched neighbors,
additive, greedy and whole-program union under the original 12-query cap.
Give each method access to deletion reduction inside that cap. Record the
first passing query and all reduction checks. Prior results and checker
failures were known when making these changes. This replay verifies
runtime behavior and measures cost on known tasks. It is not a holdout.
