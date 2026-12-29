# Combining failed pytest submissions

Can the import in one failed run make a call in another run work? Can a
seemingly unrelated line prevent the whole repair from running? These two
questions came from inspecting archived pytest patches. They led to two
experiments on complete, reviewed source files.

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

## Reproduce

Run with Python 3.11 or later for Mosaic, Git, and a separate Python 3.9
for the historical programs. Use a trusted disposable environment as
described in [the execution guide](../SECURITY.md). The first command
fetches the checksummed sources and constructs the pool. Inspect the
inputs before running the other commands.

```sh
export MOSAIC_LEGACY_PYTHON="$(command -v python3.9)"
python3 -B -m bench.independent_pool_inputs --fetch
python3 -B -m bench.independent_pool work/pytest-trial work/pytest-public.json.gz
python3 -B -m bench.independent_pool_verify work/pytest-public.json.gz
```

The [input pins](independent_pool_inputs.json) identify the source trees,
calibration snapshots and dependencies. Keep the private roster and
measurements locally. Only hashes, outcomes and costs belong in the
published record.
