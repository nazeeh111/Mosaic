# How far can one execution travel?

## Protocol before completing the matrices

A hundred patches can reuse the same file. That does not mean a test
of that file always has the same outcome. An import failure in another
module can prevent the whole suite from running. We will measure both
the opportunity and the risk with the original programs and native
batch probes. No model is involved in making or testing combinations.

These are exposed development cases. We selected them after inspecting
[earlier controls](COHORT.md), the [transfer](TRANSFER.md), counts of
file versions, some individual and combined observations and known
successes. We already know that a joint change can help on the first
two tasks. We also know of import failures and a failed transfer on the
third. This is a new exhaustive comparison, with no claim of blind
generalization.

Use the 17 pinned source archives in `sources.json` and previously
accepted inputs in `production.jsonl` and `transfer.jsonl`. For each
editable path deduplicate file bytes, including the base. Use every
Cartesian combination. No reference edits, fragments from excluded
workers, new tokens, synthesized code or selected test changes may enter
the pool. Keep the full input count even when two versions are identical.

| Task | File versions | Whole programs | Local questions on each file |
| --- | ---: | ---: | --- |
| Django 14315 | 7 × 8 | 56 | Base client inheritance and override, PostgreSQL options and omission |
| SymPy 19783 | 6 × 7 | 42 | Dagger right unit, plain product and adjoint square, operator left unit |
| SymPy 14248 | 10 × 6 × 6 | 360 | String including sum, pretty and LaTeX with each product variant |

Run all **458** full batch probes after review in isolated copies of
the pinned sources. Check every original program against the earlier
measurements. Record load errors separately from other failures and
keep incomplete executions. Reuse a recorded full test only for the
same complete program under the same checker and inputs. Seal the
questions, sources, proposed comparisons and timing policy before
examining new joint results.

### Two different contracts

1. **Integrated** runs the original probe on all chosen files together.
   For a local prediction, put only the chosen file into the base,
   execute the probe and read its assigned answers. Combine those
   answers for the proposed files. Compare predictions with every
   actual integrated result. Record both kinds of errors and import
   failures. Stress the assumption by also assigning the right unit
   question to the operator. Prior data suggested this is unsafe.
   No predicted answer can certify a joint pass or prove a joint miss.
2. **Isolated plus integrated** explicitly requires each local check
   to pass in its base context, then all checks to pass together.
   Evaluate a local input only once. Failure in that context refutes
   every combination containing it under this stronger contract.
   Count exactly how many actual integrated successes that rule would
   exclude. Separately compare requiring each group to pass in
   isolation alone. These three definitions can yield different sets
   of winners. Never report the third as fixing the original issue.

The primary question is how much of the joint outcome is predictable
from the local measurements. For each task report the full confusion
table, individual disagreements and unsupported assumptions. Compare
all joint programs, all isolated projections followed by actual
verification of each surviving combination, and short-circuiting on
one local group at a time, including the best group order selected in
hindsight. Count all distinct invocations and charge their recorded
wall and CPU times from the common table. Also charge the original
base and input pool when simulating normal Mosaic recovery. Include
failures, acquisition, planning, reruns and separate validation costs.
Report the number of surviving answers available, the first working
answer in fixed base-first file order, and any misses. Compare against
earlier selection, whole and adaptive outcomes where implementations
and budgets differ. An exhaustive inventory is a different task from
finding one answer. Do not treat a ratio against complete enumeration
as a speedup over a competitive early-stopping search.

Use fresh copies and the independent upstream checks for new public
successes. Charge every distinct nominated program and confirm
successes a second time. Retain earlier excluded submissions, changed
answers, failed checks and limits. Directly repeated historical public
answers and the new measurements are a development resource. Original
agent latency and cost are unknown. Predictions of one agent are
potentially correlated with others.

### Precedents

[Build Systems à la Carte](https://www.microsoft.com/en-us/research/wp-content/uploads/2018/03/build-systems-5ab0f42d0f937.pdf)
separates the order of evaluation from the decision to rebuild.
[AccMut](https://arxiv.org/abs/1702.06689) shares execution for mutants
with equivalent states. [PatchFusion](https://arxiv.org/abs/2607.01597)
combines candidate edits without test feedback. These are precedents
for reusing work. The question here is when a failed multi-file
submission can donate a behavior to another and how much evidence
is needed to distinguish that from an interaction between files.

## First two closed tables

The first two complete public tables are fixed. These SHA-256 values
cover the canonical JSON for each case including program identities,
order, charges and observations, before additional grading.

* Django 14315 has zero public passes among 56. The record digest is
  `e7d2bcfa63dc73f3e7ea21cc042665c661dc060ba45a5cb0ed05e1a1727ee448`.
* SymPy 19783 has 15 public passes among 42. The record digest is
  `7d96afe168eefd643fa8974de4226938632e502d95beecdbde0109b966d2b8ea`.
  Each passes every corresponding isolated check. All 15 go to the
  mapped upstream tests. One was already a known success. The other
  14 are new to this study's original search table. Other historic
  studies of the same case can still overlap these combinations.

The third public table is still being measured. No result from one case
changes another. In addition to the mapped upstream methods, run the
[existing 266 comparisons](challenge_cases.py) on the unchanged base,
the upstream change and every public success on 19783. Check every
nominee twice even if it fails the first comparison. These are exposed
reference checks. A match is limited to the observations tested.

## Measured inventory

The [full tables](results/factors.json.gz) now include all 458 programs.
Both early seals still match. A second reconstruction from the archives
matched the file choices, tree and patch identities of every program.
All 65 overlaps with earlier probes reproduced their verdicts and patches.
The final 14248 record digest is
`18e7a30ee46122b8b2d36cb9237d675f3bc01c597a122cb0c75be7ee05293de5`.
Here and below an input is one eligible archived submission. Duplicate
programs only need one execution. See [sources](sources.json) and
[the eligibility rules](sources.py).

| Task | Inputs of 17 | Distinct inputs | Both pass | Local only | Joint only | Both fail | Differing answers |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Django 14315 | 14 | 12 | 0 | 0 | 0 | 56 | 0 |
| SymPy 19783 | 11 | 10 | 15 | 0 | 0 | 27 | 0 |
| SymPy 14248 | 10 | 10 | 0 | 0 | 0 | 360 | 36 |

Agreement about a complete pass hides mistakes. In 14248 an import
error prevented 36 programs from loading. On 31 of those, the separate
files predicted success for one or more checks. There were 30 differing
pretty-print answers and six LaTeX answers. Another 54 programs raised a
type error on both pretty checks. In 19783 seven programs raised a name
error for both the plain product and the adjoint square. The contract
counts these as failed behaviors. No timed-out or incomplete probes
were dropped. Assigning the right unit test to the other file in 19783
changed 28 predictions and incorrectly rejected **all 15** joint
successes. Do not infer isolation from a plausible file name.

### Replay costs

These are sums of real public batch measurements under different query
orders, including failed probes. Each unique program requested by a
policy is charged once. Two columns give the cost of finding a first
public success in lexicographic file order or finishing a miss. The
other two inventory all qualifying programs. Every method below first
charges the base and all eligible submissions. In the scoped rows a
candidate must pass locally and together. This is a stronger contract.
All four found 15 programs on one issue and missed two issues when
inventorying. Their first joint pass was point (2, 1) on 19783.

| Queries after the input pool | Inventory calls | Inventory wall / CPU seconds | First calls | First wall / CPU seconds |
| --- | ---: | ---: | ---: | ---: |
| All integrated programs | 458 | 15,302.17 / 1,036.76 | 435 | 14,199.12 / 969.34 |
| All local views then integrated survivors | 69 | 2,414.51 / 151.26 | 55 | 1,706.08 / 109.58 |
| Stop at first local failure in file order | 59 | 2,130.56 / 130.67 | 44 | 1,372.56 / 86.18 |
| Fewest calls among file orders, hindsight | 58 | 2,028.30 / 126.74 | 43 | 1,270.30 / 82.25 |

Without the pool charge, inventory required 458, 61, 44 and 40 calls
respectively. The first-success comparison required 432, 47, 22 and 18.
Predicting from local views alone took 54 calls including the pool, or
46 without. It verified zero programs. The two negative issues dominate
these differences. This does not measure an end-to-end speedup.

In the [earlier study](COHORT.md), the adaptive and paired methods
both repaired Django with finer edits. The whole-file search missed.
On 19783 the first public hits took four, one and eleven proposals
for adaptive, paired and whole respectively. All three missed 14248
after twelve attempts. A cheap joint proposal can beat inventory.

### Which result survives stronger checks?

Every one of the 15 public successes passed the six upstream methods
twice. Only **10 of 15** matched all 266 further comparisons twice.
The base differed on 52. All five programs using version 3 of
`dagger.py` produced exactly the same 31 differences. Versions 2 and
5 matched the reference for all five passing operator files. Indices
start at zero for the unchanged file. The differences included 20
generic products, one rendering, and two each for left, right, chained,
sandwiched and adjoint products. These compare observed values and
representations. They need not represent 31 separate defects.

The previously paired and whole search answer (3, 3) belongs to the
weaker group. The previous adaptive answer is outside this whole-file
table and [matched the additional comparisons](results/challenge.json).
These checks were exposed. Ten programs for one issue are one issue
recovered. They do not establish ten independent discoveries.

### How much can a one-proposal search prove?

[Replay the planner](factor_recovery.py) with each distinct file
version as an indivisible alternative. Each local question tests that
file on the base. A joint question tests whether any local pass was lost
after assembly. This scoring counts a lost local pass once as an
integration problem. Passing every question requires all local and
all integrated checks. The solver can see only answers it requested.
The verifier then enumerates the whole table separately.

| Task | Observed programs | Unique batch probes | Wall / CPU seconds charged | One-proposal result |
| --- | ---: | ---: | ---: | --- |
| 14315 | 14 | 17 | 173.83 / 12.42 | Proved one unavoidable failure across 56 programs. The witness lacks `inherit-empty`. |
| 19783 | 12 | 14 | 726.95 / 41.20 | Found (3, 3), which fails the broader comparison. |
| 14248 | 12 | 26 | 844.77 / 58.21 | Proved `str-product` impossible in this space. The witness misses four checks. The optimum is three. |

This is a retrospective replay using actual measurements. It tests the
[proof](../docs/algorithm.md#proving-a-limit-without-running-every-combination)
on a limited choice of whole files. A new edit or different check can
change the answer. The weaker result on 14248 is intentional evidence
of a search gap. The proof correctly declines to certify four as the
minimum. The replay prints its own additional planning time.

### Accounting and reproduction

Public preparation and setup took 207.12 elapsed and 18.19 CPU seconds
on top of the 458 measurements. The [separate grades](results/factor-grades.json.gz)
charge 1,556.87 / 106.22 for 30 upstream runs and 2,790.27 / 148.45
for all 32 panel measurements and panel setup. Across the six driver
invocations, including interpreter and setup overhead, the local time
utility reported **19,945.91 elapsed and 1,319.41 CPU seconds** in sum.
Those outer timings are author-reported. Some invocations overlapped
on a busy host. They are not the elapsed span of the campaign.
Existing archives and dependencies were local. Download, human review,
development, offline analysis and the original workers' costs are
outside that sum. No new model calls were made by the search or graders.
Historical agent costs and latency are unknown.

Run the source-free checks with Python 3.11 or newer.

```sh
python3 -B -m bench.verify_factors
python3 -B -m bench.verify_factors --json
python3 -B -m bench.verify_factor_grades
python3 -B -m bench.factor_recovery
```

For native execution follow the [setup guide](README.md#reproduce)
and [execution boundaries](../SECURITY.md). Use 3.11.15 for 14315
and 19783, 3.9.6 for 14248. Prepare an empty local directory. Review
all generated patches before executing them in an isolated environment.

```sh
python3 -B -m bench.sources 14315 19783 14248
python3 -B -m bench.factor_study prepare work/grid
# Review work/grid/<case>/review first.
python3 -B -m bench.factor_study measure work/grid
python3 -B -m bench.factor_study pack work/grid
python3 -B -m bench.verify_factors --public work/grid/factors.json.gz
python3 -B -m bench.factor_study grade work/grid --case 19783
python3 -B -m bench.factor_panel work/grid
python3 -B -m bench.verify_factor_grades --pack work/grid --grades work/grid/grades.json.gz
```

The last three commands use the published selection. Repeated timings
and the upstream test runner's timed log digests will naturally differ.
The measured setup reads all receipts before combining them. Preserve
original failures and do not mix incompatible interpreter or source pins.
