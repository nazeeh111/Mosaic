# Combining failed pytest submissions

Can the import in one failed run make a call in another run work? Can a
seemingly unrelated line prevent the whole repair from running? These two
questions came from inspecting archived pytest patches. They led to two
experiments on complete, reviewed source files.

**Two recovered tasks in a selected development sample.** On fixture display,
Mosaic's adaptive method combined edits from two failed programs. The exported
file passed all 26 tests twice. On log capture the adaptive search missed.
Removing a single invalid assignment from one failed file passed all 15 tests
twice. A one-donor baseline solved both tasks, so this experiment establishes
the feasibility of combining failed runs and gives no evidence of superiority
over the best single-run transformation.

The [public record](results/independent-pool-public.json.gz) was fixed in
`c34b905` before opening the upstream test changes. Review the
[grade](results/independent-pool-grade.json.gz), [source comparisons](results/independent-pool-attribution.json.gz)
and [additional diagnostics](results/independent-pool-stress.json.gz)
without executing a submission.

```sh
python3 -B -m bench.independent_pool_verify bench/results/independent-pool-public.json.gz \
  --grade bench/results/independent-pool-grade.json.gz \
  --attribution bench/results/independent-pool-attribution.json.gz \
  --stress bench/results/independent-pool-stress.json.gz \
  --costs bench/results/independent-pool-costs.json.gz
```

## Scope and prior exposure

We screened the 30 [SWE-bench Verified submissions](https://github.com/SWE-bench/experiments)
pinned in [sources.json](sources.json) and [expansion.json](expansion.json).
We inspected possible tasks by their changed files and hunk locations,
then read failed patches on several pytest issues. We chose the following
two because their partial edits looked complementary and historical
pytest could run locally. Both are development tasks. We saw the issue
descriptions, pull request discussion and upstream source changes while
calibrating. We kept the upstream test changes out of all search decisions.

| Task | Editable file | Reported passes excluded | Other files excluded | Submissions replayed | Distinct programs |
| --- | --- | ---: | ---: | ---: | ---: |
| [Fixture display](https://github.com/pytest-dev/pytest/issues/7126) | `src/_pytest/setuponly.py` | 21 | 2 | 7 | 6 |
| [Log capture](https://github.com/pytest-dev/pytest/issues/7569) | `src/_pytest/logging.py` | 23 | 2 | 5 | 5 |

Use every distinct submitted tree within the declared source scope after
filtering. Exclude missing or ambiguous outputs, known invalid runs, patches
longer than 12,000 characters, unsupported Git operations and patches that
fail to apply. Keep the identities of excluded submissions and the mapping
from identical trees to multiple runs. Restrict any claim of a new solution
to the admitted failed pool. Many other runs solved these tasks.

## What the public checks measure

Use CPython 3.9.6 and both historical pytest checkouts. Use eight versioned
source packages and supply the build-time version string `0+local`.
No package installation script runs. [The public probe](independent_pool_probe.py)
uses the historical fixture implementations with minimal in-memory test
objects. Each program runs in a separate process.

* [Pytest 7205](https://github.com/pytest-dev/pytest/pull/7205) concerns a
  warning raised when displaying a binary parameter under Python `-bb`.
  Our first test preserved unquoted strings as described in the initial PR.
  The final change adopted a representation for every type. The positive
  control failed both string checks in the initial contract. Keep that
  observation. In the amended contract check binary values at setup and
  teardown, two strings, a number, a sequence and an unparametrized
  fixture. Short strings must include their quotes. Nothing in the probe
  requires a particular truncation limit.
* [Pytest 7571](https://github.com/pytest-dev/pytest/pull/7571) concerns
  persistent handler settings after a test. Check no change, a temporary
  scope and one permanent level change using either the root or a named
  logger. The upstream positive control failed our two additional checks
  for repeated changes. Record those results for every program as
  diagnostics. They do not guide search or decide the primary grade.

For each case the unchanged snapshot must fail the amended contract.
The historical control must pass it and every admitted input must fail.
Archive status alone gives no credit. A broken interpreter or dependency
invalidates the execution. Syntax or initialization errors in submitted
source are recorded as program failures.

## Methods fixed before upstream grading

[Search](independent_pool.py) uses the Mosaic solver from `3fab9ad`.
Test selection, compatible whole-program unions, recurrent edit support,
greedy search, evolution, additive and paired search, frozen and adaptive
policies, propagation, function composition and [rebasing](rebase.py).
Use at most eight additional distinct programs with seed 378, stop after
the first public pass, and skip deletion reduction. Repeat the selection
or the strongest observed failed witness. Preserve the failing checks
and whether enumeration was complete.

[The experimental rules](independent_pool_search.py) are implemented
only for this comparison. They operate on repository source and submitted
files. The controls, test results and problem numbers are absent from the
proposal interface.

1. Recognize a new unary call whose removal restores the exact old file.
   The callee must lack an observed binding. For the **peer** method
   take a matching import from a different program whose only change
   was that import. For **local** find the callee's definition in the
   checkout and generate its import from the existing module path.
2. In **peer-style** and **local-style**, look for a literal integer
   keyword in existing calls to that function. Try its most common
   observed form first. The plain versions use only the wrapped value.
   This rule was motivated by the calibration source. Check separately
   whether reusing that convention matters for acceptance.
3. For a class with an unchanged getter and no setter, remove a new
   constructor statement that assigns directly to the property.
   This alternative uses just one program and is available to all
   four experimental methods. Do not credit it to a second run.

All methods have the same proposal cap. Reuse exact public observations
across methods. Charge each method for executing the base, all distinct
inputs, its new trials and the fresh public replay. Include the time
spent generating and ranking candidates. Separate shared physical time
from the sum of these method charges. Original model bills and latency
are unknown. Recovery makes zero model calls.

## Independent check

Seal all public choices before opening the upstream test changes. Use a
fresh tree with those changes and apply the exported patch through Git.
Grade the complete changed Python test modules where supported, retaining
initial runner failures and any compatibility amendments. Require a failing
base, a passing historical control, no passing admitted original and two
passing executions of the chosen bytes. Report shared answers, regressions
and any ungraded programs. A test module is only a subset of the project
suite. This local replay has no official leaderboard standing.

### What happened

The [native runner](independent_pool_pytest.py) loads the historical package,
its test configuration and the entire changed test module in a fresh process.
We checked exact test IDs and setup, call and teardown outcomes. A skip,
unexpected runner failure or different set of tests stops the grade.

* In `testing/test_setuponly.py` the base passed 16/26 and the historical
  control passed 26/26. One original raised `NameError` during import.
  The other five original programs failed at least ten tests apiece.
  Five distinct nominations each passed 26/26 twice.
* In `testing/logging/test_fixture.py` the base passed 14/15 and the control
  passed 15/15. Four distinct originals failed on the module. A fifth failed
  before collection. The first grade stopped here. The amended runner accepts
  a pre-collection failure only when pytest reports an internal error with
  an `AttributeError` in the edited file's own session-start call stack and
  the exception originates in that file. The same original failed at line 294
  on replay. We kept all 18 completed display jobs with their runner hashes,
  reran all nine logging jobs, and accounted for both attempts. The sole
  nominated file passed 15/15 twice. No search or test changed.

The [attribution check](independent_pool_attribution.py) maps raw edits back to
their observed source files and proves that no smaller set covers them.
The whole-program union, evolution and plain peer method selected `2fb3fff5`.
An AppMap Navie submission supplied an import. Agentless 1.5 and UGAIForge
submitted the same tree containing the call. Adaptive and several other
methods selected `ed7d15bb`, which uses an import from a SWE-agent run.
Each file needs two distinct submitted programs in this edit vocabulary.
The local method can generate a working import from the checkout itself.
The logging repair `7a16dd75` came from removing one new assignment to a
read-only property in a Composio submission. It retains unrelated changes,
including lost docstrings and redundant initialization. Review it before use.

We separately applied just the target-file hunks from all 30 archives per
task without executing excluded submissions. In each task 27 files were
comparable, two patches failed application and one targeted other paths.
The plain union matches seven archived files byte for byte and eight after
Python syntax-tree normalization. The adaptive result matches two under
either comparison. The other four nominees have no exact or normalized
match in the comparable set, though the peer-style file exactly reproduces
the historical control. Matching a file says nothing about the rest of a
submission. A file that differs only by import location can still implement
the same behavior.

### What the native tests missed

[Additional tests](independent_pool_stress.py) ran only after choices were
fixed. They cannot change the primary grade.

* All five display repairs accepted the 32 string and byte parameters.
  The plain versions, including adaptive, matched **30 of 64** historical
  setup and teardown displays. Both style methods matched **64 of 64**.
  A single observed checkout call to `saferepr` supplied the truncation
  limit of 42. Without long inputs, the public and upstream tests could
  not distinguish these results. The base completed just one of 32 cases.
* For logging, pairs of real tests changed a shared handler's level twice,
  then checked that the same handler started the next test at its original
  level. The nominee passed **32 of 32** of these restoration checks.
  The base and historical control each passed **0 of 32**. This extends a
  failure we already saw during calibration. It gives no independent estimate
  of how often the method improves on maintainers' fixes.

### Searches, latency and cost

Each task cell gives additional distinct trials followed by the independent
result. A miss means no public nomination within the budget. None of these
misses exhausted the possible repair space. Across 32 method–task pairs,
15 succeeded and 17 missed. The same six files account for all successes.
The 129 charged trials contain 73 distinct new programs across the two tasks.
For display the closest failed examples missed binary teardown, empty text
and the unparametrized case. For logging most failed witnesses missed
restoration after a root or named logger change.

All times are seconds summed over the two tasks. Search includes planning
and public execution. The last two columns also charge the method for
independently checking all distinct original programs and running each
nomination twice. The shared upstream controls cost a further 172.85 wall
and 9.75 CPU seconds. A method with no nomination incurs no nominee charge.
Do not sum rows to obtain physical cost. Methods reuse measurements, and
variable load on the shared host makes small timing differences unreliable.

| Method | Display | Logging | Search wall | Search CPU | With grade wall | With grade CPU |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| select | 0 miss | 0 miss | 145.0 | 10.4 | 1094.4 | 58.8 |
| whole | 3 recovered | 8 miss | 247.1 | 17.9 | 1298.5 | 72.4 |
| consensus | 1 miss | 0 miss | 148.9 | 10.7 | 1098.2 | 59.1 |
| greedy | 8 miss | 8 miss | 263.1 | 18.7 | 1212.4 | 67.1 |
| evolve | 2 recovered | 8 miss | 271.0 | 17.7 | 1322.5 | 72.1 |
| additive | 8 miss | 8 miss | 268.8 | 19.0 | 1218.1 | 67.4 |
| paired | 8 miss | 8 miss | 247.6 | 17.8 | 1196.9 | 66.3 |
| frozen | 2 recovered | 8 miss | 233.7 | 17.1 | 1318.0 | 72.9 |
| adaptive | 2 recovered | 8 miss | 248.3 | 17.5 | 1332.6 | 73.2 |
| propagate | 2 recovered | 8 miss | 251.9 | 17.5 | 1336.2 | 73.3 |
| compose | 2 recovered | 8 miss | 255.2 | 17.6 | 1339.5 | 73.4 |
| rebase | 3 recovered | 8 miss | 262.2 | 18.6 | 1346.5 | 74.3 |
| local | 1 recovered | 1 recovered | 179.5 | 12.3 | 1299.3 | 70.6 |
| peer | 1 recovered | 1 recovered | 167.8 | 12.0 | 1257.4 | 69.1 |
| local-style | 1 recovered | 1 recovered | 180.2 | 12.3 | 1292.7 | 70.5 |
| peer-style | 1 recovered | 1 recovered | 186.1 | 12.4 | 1328.9 | 71.0 |

### End-to-end CLI and physical cost

[Two clean CLI runs](independent_pool_cli.py) created separate local Git
fixtures, imported all seven eligible fixture-display prediction archives
through `mosaic ingest --instance`, and used `recover --no-reduce` without a
cache. The solver reproduced both frozen tree and patch hashes. Decision
replay, a minimum contributor count of two, `mosaic verify --patch`, Git
application checks and a clean fixture all passed.

| CLI method | Recovery wall seconds | Test processes during recovery | Complete wall seconds | Complete CPU seconds |
| --- | ---: | ---: | ---: | ---: |
| Adaptive | 98.91 | 11 | 160.53 | 12.41 |
| Whole union | 128.40 | 12 | 197.21 | 14.79 |

The [process costs](results/independent-pool-costs.json.gz) include startup,
shared work, the interrupted grade and the retry. They total **4,399.16 wall
seconds and 243.33 CPU seconds** over the following nine commands. Public
search spent 1,054.02 wall and 67.35 CPU seconds inside the process. Original
inference costs, latency and machine prices are unavailable. There were zero
model calls during recovery. This accounting excludes downloading archives,
exploratory work, developing the benchmark and maintaining the harness.

| Stage | Wall seconds | CPU seconds |
| --- | ---: | ---: |
| Search with calibration checks | 1,056.64 | 67.65 |
| Native positive and negative controls | 185.51 | 10.31 |
| Interrupted native grade | 1,756.68 | 86.60 |
| Resumed grade with all logging cases rerun | 394.05 | 21.67 |
| Separate replay of 86 trees and Git checks of 11 selections | 185.76 | 6.07 |
| Post-search attribution and archive comparison | 62.47 | 4.73 |
| Additional lifecycle and display checks | 400.31 | 19.10 |
| Adaptive CLI | 160.53 | 12.41 |
| Whole-union CLI | 197.21 | 14.79 |

## Reproduce

Run with Python 3.11 or later for Mosaic, Git, and a separate Python 3.9
for the historical programs. We used 3.14.7 and 3.9.6 respectively on macOS.
Use new output directories for a cold run. To reproduce this solver exactly,
copy the `mosaic/` directory at `3fab9ad` and the current `bench/` directory
into a fresh workspace. The amended runner handles both tasks directly.
Use a trusted disposable environment as
described in [the execution guide](../SECURITY.md). The first command
fetches the checksummed sources and constructs the pool. Inspect the
inputs before running the other commands.

```sh
export MOSAIC_LEGACY_PYTHON="$(command -v python3.9)"
python3 -B -m bench.independent_pool_inputs --fetch
python3 -B -m bench.independent_pool work/pytest-trial work/pytest-public.json.gz
python3 -B -m bench.independent_pool_verify work/pytest-public.json.gz
python3 -B -m bench.independent_pool_replay work/pytest-public.json.gz --output work/pytest-patches
python3 -B -m bench.independent_pool_grade work/pytest-public.json.gz work/pytest-native --grade work/pytest-grade.json.gz
python3 -B -m bench.independent_pool_attribution work/pytest-public.json.gz work/pytest-patches work/pytest-archive-comparison.json.gz
python3 -B -m bench.independent_pool_stress work/pytest-public.json.gz work/pytest-patches work/pytest-stress.json.gz
python3 -B -m bench.independent_pool_verify work/pytest-public.json.gz --grade work/pytest-grade.json.gz --attribution work/pytest-archive-comparison.json.gz --stress work/pytest-stress.json.gz
python3 -B -m bench.independent_pool_cli work/pytest-public.json.gz work/pytest-adaptive --method adaptive
python3 -B -m bench.independent_pool_cli work/pytest-public.json.gz work/pytest-union --method whole
```

The [input pins](independent_pool_inputs.json) identify the source trees,
calibration snapshots and dependencies. Keep the private roster and
measurements locally. Only hashes, outcomes and costs belong in the
published record.
