# From a failed run to a reviewable patch

Use Python 3.11+ and Git. Run `python3 -m mosaic` from the source root or
install the command in your development environment. Everything below runs
locally. Check [execution boundaries](../SECURITY.md) before handling
someone else's code.

## One-command recovery

For reviewed source patches against one committed Git base, run

```sh
mosaic rescue patch-a.diff patch-b.diff
```

For a local branch history mixed with a patch, run

```sh
mosaic --state .mosaic rescue --base main --branch first second.diff --runner pytest
```

This uses the committed tests under `tests/` and the committed source
at `HEAD` unless you supply `--base`. Every patch must apply directly
to that base. Use `--start` for another test directory and `--pattern`
to choose test files. The default is `unittest`. For pytest, install
the optional adapter in the project environment. Use `--timeout` to
change the default of 60 seconds per command.

Mosaic takes the union of the source files changed in patches and
on each first-parent branch step, including reverted edits. Each tip
must descend from the base within 128 such commits. The command
rejects changes under the specified test directory, common test file
names, and common test runner configuration files. Keep the reviewed
tests fixed. These checks cannot establish trust in arbitrary code.
Use [a disposable environment](../SECURITY.md) for external inputs.

The command records the snapshots in a single transaction. It tries
up to 24 additional programs by default. Use `--budget N` to change
this. It uses [separate](algorithm.md#learning-which-files-to-combine)
with ordinary adaptive fallback and fresh confirmation. It audits the
report before returning it. For a difficult search, run the same command
again with `--budget 24` to allow 24 more new proposals. A rerun first
audits the previous result, keeps earlier snapshots, reuses matching evidence
and checks the base and final result afresh. See the [216-commit replay](../bench/HISTORY.md).

To start over or change the repository, base,
editable file list, runner, timeout or test IDs, select a new task
directory with `mosaic --state PATH rescue …`. Keep it private.
The normal `.mosaic` directory ignores its own files in Git.

In a terminal, the receipt shows the patch or an exact command to
reproduce a failure. Use `--json` for a machine-readable receipt.
Redirection also selects JSON. `cost` covers recovery. The extra
discovery process is reported separately. `seconds` includes setup,
discovery, recovery and the final audit. Exit 0 means a passing
result or a passing base. Exit 1 means an unresolved search. Exit 2
means invalid input or inconclusive evidence. A passing public test
is still a reason to use a separate acceptance suite.

For another language, partial files, a custom gate or detailed control,
use the steps below.

### Select files from mixed attempts

An agent may have committed a useful edit alongside new tests, a
reproduction script or unrelated fixes. To keep just the reviewed
source files and run the original committed tests, use

```sh
mosaic rescue --base main --branch first ../second.patch --worktree ../third \
  --only src/parser.py --only src/format.py
```

Each `--only` names a literal repository-relative file, including the
directories leading to it. Use a separate `--state` from unrestricted
trials. Every input patch must change a selected file. For renames and
copies regenerate the patch with `git diff --no-renames`. Select both
old and new paths when both sides matter. A branch may include commits
that only change excluded files. Mosaic preserves those steps even when
the selected files are unchanged. The index and working files stay put.

The selected paths are also the editable scope of a follow-up worker.
Use `--path` instead when you want to add files to automatic discovery.
You cannot use either option to select a recognized test file.

A selected input can behave differently from the original complete patch.
All verdicts and novelty claims apply to those files over the committed
base. See `selected_paths_only` in the JSON receipt and `selected-` run
names in the evidence. The rest of the base, including tests and project
configuration, must still be trusted.

### Run a worker only if recovery misses

```sh
mosaic rescue first.patch second.patch --coverage --then my-agent '{task}'
```

Everything after `--then` belongs to the worker. Mosaic checks the
inputs and tries recovery first. On a stable miss it replays the closest
measured failure, starts your command at that version in a temporary
checkout, and reruns recovery. Passing, unstable and inconclusive
searches launch no worker. A nonzero worker exit still leaves its
contributions available. Only the explicit worker can request model
inference when using ordinary local tests.

The shortcut allows one launch per command in this task. Its timeout
is 900 seconds. Agent cost is unknown, even though there is no dollar
reservation. The environment follows [worker rules](agents.md#wrap-a-command).
`{task}` as a separate argument receives JSON. A worker can also read
`MOSAIC_TASK`. A new command or plan can authorize new spending.
No worker runs unless `--then` or `--plan` is supplied.

To start without any earlier attempts, name the files the worker can
change. The goal is to restore the committed tests.

```sh
mosaic rescue --path src/parser.py --path src/render.py --plan team.json
```

The [team plan](agents.md#drive-a-bounded-team) sets the commands,
reservations, timeouts, optional environment variables and live
feedback limits. Use `drive --history` for history-based routing.
`--budget` overrides the plan's search budget per recovery round
without authorizing additional workers. `--quick` and worker dispatch
are separate modes because quick search can leave inputs ungraded.

In JSON, `team.calls` and `team.reserved_usd` cover the plan, including
earlier invocations. `team.invocation` covers only this call. It breaks
test work into search, handoff reproduction and feedback, and reports
worker elapsed time and any known fixed prices. Top-level `test_processes`
includes discovery. `attempts` counts fresh program proposals across
all rounds including feedback. `final_first_hit` refers to the last
recovery round and can be zero when an earlier experiment found the
repair. `cost` comes from that round's report. Worker waiting time and
tests can overlap. Use top-level `seconds` for end-to-end elapsed time.

The [handoff example](../examples/handoff.py) uses a scripted worker
and a separate acceptance check. The worker receives a partial repair
and returns its files to that state after trying a different edit.
`cross_run_required` asks if all recorded edit IDs occur in one run's
history, including its initial code. `after_handoff` separately removes
edits already present in a worker's recorded starting version. Its
`cover` lists one set of sources for the remaining edits, with a
minimum-size flag. Missing coverage or an unrecognized starting version
leaves this cover unknown. Imported patches without a recorded start
remain possible sources. The attribution concerns where the code was observed.
It cannot establish who first invented it.

### Recover uncommitted work

Use this when an agent is already editing a repository and you have
no transcript. Run at the root of a trusted repository with committed
tests.

```sh
mosaic rescue --worktree .
mosaic rescue --base main --worktree ../editor-a --worktree ../editor-b
```

These are separate examples. Each worktree root must share the requested
base commit and have at most 128 commits after it along first parents.
The worktrees can be linked checkouts or separate local clones.
You can mix them with patches and branches on the same base.

Mosaic records each commit, the staging area when it differs from the
tip, and tracked working files when they differ from the index. Even
`git add file.py` followed by editing it back to its original contents
leaves a useful staged version. The worktree itself supplies the run
identity. Two inputs from the same directory can be different versions
of one run. They do not count as two independent workers.

Use normal, fully populated checkouts. Git can hide changes to files
marked assume-unchanged or skip-worktree. Untracked files are excluded.
File modes, unresolved merges, changed tests, binary edits and symlinks
can prevent capture. Mosaic compares literal contents without checkout
filters. It checks the observed paths again during capture and declines
the batch on detected drift. This cannot guarantee a point-in-time
view of a changing directory. Let writers finish for a stable capture.

The command never applies or stages a change. The output patch is relative
to the committed base. Use a separate clean checkout to try it. In the
JSON receipt `worktrees` lists the number of commits and the captured
version digests in input order. Rerun to add new versions within the
same scope. If an agent begins touching additional files, select a new
`--state` and include all relevant inputs.

### Try a repair before testing every snapshot

A long Git history can take hundreds of test runs before the first
repair. To bound that work, add `--quick` and pick a trial budget.

```sh
mosaic rescue --quick --budget 64 --base main --branch first --branch second
```

The command still imports every commit. Now submitted programs and
new combinations share the same budget. Discovery, the base and two
confirmations are separate. For the standard rescue runner a budget
of 64 allows at most 68 test processes including those four. A passing
patch still has to pass the whole committed suite twice in fresh copies.
Mosaic makes no promise of finding it within that budget.

Check `cost.unmeasured_history` in the JSON receipt. It counts distinct
non-base programs without a verdict in this search. Some could already
pass. A quick miss can also overlook a working submitted patch.
To check all originals after a quick success, repeat the same command
without `--quick` and set `--budget 0`. The previous solution can be
reused and has to pass again. Read `new_over_failed_pool` only after
that check. For an explicit task use `mosaic recover --method quick`.

### One failing equality

If one test compares an entire record, start with ordinary `mosaic rescue`.
For instance, a test might use `self.assertEqual(export(rows), expected)`
or a pytest `assert export(rows) == expected`. The built-in runners can
record which positions disagree when the assertion fails. No test
rewriting by Mosaic, extra test process or coverage switch is required.

The comparison must come from a recognizable call in the checkout.
Both sides must be matching built-in containers with 2 to 256 entries.
Lists and tuples use sequence order. Dictionaries use sorted string
keys and require identical keys. Values can include small, nested
built-in containers, finite numbers, text and bytes. A nested record
counts as one outer position. A changed assertion site or outer
structure can make the observation unusable. Arbitrary comparators,
missing tests, errors and skips cannot supply a successful verdict.

The planner tries to separate edits that changed useful and harmful
positions together. When effects overlap, it can reuse the measured
change in distance between two programs differing by one edit.
[How the experiments work](algorithm.md#one-equality-many-positions).

If a witness preserves every prior match and reduces the number of
differences at the same assertion, `next.json` can identify the remaining
positions, **counting from one**. A mismatch at one position can have
several causes. The item remains one failed test. Before resuming, Mosaic
checks the recorded differences again. Keep [the ledger private](../SECURITY.md).

### Test the next small change

When `next.json` includes `progress.focus`, start with its one-based
`fix` positions. Keep all previously matching positions and passing
tests. With a candidate patch relative to the original base, run

```sh
mosaic verify --against path/to/next.json --patch candidate.patch
```

For edits in the current checkout, use `--worktree .` in place of
`--patch candidate.patch`. Only editable files are read. Use the
same `--state` as the recovery. Mosaic first rechecks the earlier
witness. A changed comparison, stale task or contradictory measurement
can block the comparison. The candidate then runs in another copy.

* `focus.met` is true for the measured subgoal if the required positions
  match without a regression. `focus.runs` shows newly matching positions,
  losses and the remaining count. A different assertion or an unavailable
  comparison can leave the result unknown. Inconsistent repeats also
  leave `focus.met` unknown.
* `passed` and exit code zero still require the full contract.
  A partial success returns exit code one. Verification records evidence
  without adding the patch to a worker history.
* The [conflict](algorithm.md#the-next-position-to-fix) applies to the
  observed comparisons. A loop can compare a different example at the
  same assertion. A score measures observed agreement and cannot
  establish the cause of the bug.

## 1. Pin what counts as progress

A task has one Git commit, an exact list of editable UTF-8 files and a
set of named behaviors. Commit the tests and source that belong to the
base. A dirty worktree can be captured later. Keep independent acceptance
tests outside the search contract.

If your base uses Python's standard test runner, start from the target
repository and run

```sh
mosaic discover --path pages.py --start tests --goal 'Clamp negative page arguments' > task.json
mosaic init task.json
```

Discovery executes tests on a disposable base copy. It freezes the test
IDs and runs the suite in a single process per candidate. An empty suite,
duplicate ID, skip or unexpected exception prevents a complete observation.
Use assertions to express expected failures. An expected failure declared
to unittest retains its usual meaning.

### Pytest projects

Install `python3 -m pip install '.[pytest]'` from the Mosaic source root
in your project's virtual environment. Return to the target repository
and run

```sh
mosaic discover --runner pytest --start tests --path pages.py \
  --goal 'Clamp negative page arguments' > task.json
mosaic init task.json
```

`--start` can name one test file or a directory. Pytest uses the committed
collection settings unless you override `--pattern`. Parameterized cases
have separate node IDs. Assertion failures and `pytest.fail` in the test
body count as red. Skips, xfail reports, setup or teardown failures,
unexpected exceptions and incomplete sessions leave the result unknown.
The adapter disables third-party plugin auto-loading and pytest's cache.
Local `conftest.py` files still run. Use a custom probe if the suite
requires external plugins, intentionally skips tests or needs a different
verdict convention. [Repeat the Boltons integration check](../bench/PYTEST.md).

### When a generated edit does not compile

With the bundled Python runners, Mosaic checks newly assembled Python
source before spending a test process. For example, two small edits
might insert `max(` and `, 0)` around a value. Neither half compiles
alone. A syntax error in such a generated file no longer prevents an
authorized worker, a live probe or `--by-call` from using a confirmed
partial result.

The `syntax_screen.skipped` list in the report identifies the
uncompiled combinations and their paths. They have no test verdict
and cannot support a claim that the search tested every combination.
The screen stops proposing after 64 skips. It never substitutes for
the normal runner on the base, complete submitted versions or a
custom probe. Run `mosaic audit` in the original Python environment
to replay the compilation decisions. A crash during an actual check
still requires attention.

### When a test crashes inside the code under repair

Discovery normally stops on an unexpected exception. If you have
reviewed the failure and want to search past it, give `rescue` or
`discover` the `--source-errors` flag. Use a new ledger. For example,

```sh
mosaic --state .mosaic-crashes rescue --branch alice --branch bob --source-errors
```

A test can now count as failed when its body runs and the last
traceback frame is a function in an editable file. Mosaic recognizes
the exact built-in types `ValueError`, `TypeError`, `IndexError`,
`KeyError`, `AttributeError`, `ZeroDivisionError`, `NameError`,
`UnboundLocalError` and `OverflowError`. It also accepts ordinary
classes defined by that module with `ValueError` as their only direct
base. Imported exception classes outside the list, errors in the test
itself, missing dependencies and broken setup or teardown remain
inconclusive. A decorator or custom test runner can obscure the test
body. Use a custom probe when its origin is ambiguous.

The exception class, file and line appear in the report. A handoff
includes the locations for its saved program. `mosaic reproduce` checks
these again, even if the same tests still fail. These locations tell
you where the exception escaped. The cause may be elsewhere. A passing
repair still has to pass the entire test suite.

### Keep a fix that broke another behavior

Run `mosaic rescue attempt.patch --preserve` in a trusted repository
with failing committed unittest or pytest checks. If an old interface
now raises a supported exception inside the source file, review the
failure and add `--source-errors`. Keep at least one check for the new
behavior and one for the regression.

Suppose callers could read `order.amount`. A patch replaces this with
`order.subtotal()`. Discounts now work, but older orders lack the new
method. Mosaic can propose a change like

```python
return order.subtotal() if hasattr(order, 'subtotal') else order.amount
```

It locates the changed operation, including inside a method. One trace
of the failing version can identify differences in attribute availability,
object identity, built-in types or empty containers. The test names,
argument strings and stack frames are unavailable as branch conditions.
Review any new attribute access for side effects. A property or custom
lookup can behave differently on an untested instance. Tracing and
testing still run your project code.

Mosaic first looks for a second version that covers all the broken
checks. It prefers the base. Two workers can also provide the pair.
It tries small structural repairs and can use a single trace to choose
where to restore an earlier operation. A condition has to leave the
observed passing contexts alone and reach at least one recorded
context of every failure. Mosaic can change two separate sites together.
The untraced suite decides. Passing patches get two fresh confirmations.

The profile is a disposable copy. Mosaic inserts a marker immediately
before the operation so earlier arguments, calls and mutations can
finish first. Markers on a skipped short-circuit path never fire.
The profile must reproduce the submitted version's verdicts. A marker
can change timing or source introspection. The exported patch contains
no markers. If an unimported draft did not compile, generated trials
can drop that file's changes and record its path in `reset_to_base`.

When two simple conditions make identical choices on this trace,
the result can list `other_conditions`. For a supported top-level
function, run the suggested `challenge` command. It tries up to four
alternatives against the original tests. When two pass, it searches
for a small call on which their answers disagree. A disagreement is
a question for the maintainer. See [how to confirm a behavior](#4-add-a-counterexample-without-losing-earlier-work)
and [the complete example](../examples/preserve.py). If no alternative
passes, `challenge` can still show the change relative to the failing
base. Check `basis` before interpreting a difference.

The default allows eight trials. Set `--budget N` to limit new trials.
A search considers at most 16 reconstructed programs including cached
trials, 48 locations and 512 checks. Each location uses a bounded set
of predicates. The mode handles ordinary Python files up to 512,000
characters and changed ranges up to 12,000 characters. Keep it separate
from the other search modes. The equivalent on an existing ledger
with a bundled runner is `mosaic recover --method preserve --budget 8`.

On a miss, look in `report.json` under `preservation.blocked`. Each
entry describes a check that never reached an observed location or
whose contexts also occurred in passing checks. A `minimum` flag
refers to the number of passing checks needed to cover these recorded
contexts. The trace omits sites with too many visits and predicates
that were undefined during any visit. A richer observation or a new
operation could still work. When the handoff starts from the traced
version, `next.json` includes this information under `shared_contexts`.
Use its `reproduce` and `check` commands to try a contribution.

See [the paired repository experiment](../bench/PCRR.md) for the
controls, alternative algorithms and limitations.

### Choose a version at each call

A decoder might handle empty packets correctly while failing on a
nonempty packet. A second version might do the reverse. If the function
has no side effects, try choosing the implementation **before** calling
it. This can avoid a call that would have raised an exception.

```sh
mosaic rescue first.patch second.patch --by-call
```

Use the bundled unittest or pytest runner. The flag adds one stage
after a stable miss, including when the ordinary source budget has
run out. It allows up to six additional branch trials. It does not
launch a worker. To run just this stage on an existing unsuccessful
search, use

```sh
mosaic combine --by-call
# Specify the function if more than one changed.
mosaic combine src/decoder.py:decode --by-call --trials 4
```

`--trials` accepts 0 to 16. Zero collects evidence and writes a task
without executing any new branch. Use `--json` for machine-readable
results on a terminal. A successful result gives `patch`. The combined
report is `report` for rescue and `receipt` for combine. Check that
file with `mosaic audit FILE`. On a repeated request for the same
successful search, Mosaic can recheck the stored patch twice instead
of rediscovering it.

After either kind of `combine`, set `R` to the folder containing the
passing `report.json` and `solution.patch`. Use the same state directory
as the original recovery.

```sh
mosaic challenge "$R/report.json" --review
mosaic certify "$R/report.json" --gate acceptance.json
```

[Review](challenge.md#compare-passing-recoveries) lets you inspect one
difference. [Certification](#4-add-a-counterexample-without-losing-earlier-work)
tests the exact generated patch against separate commands. Add
`--refine-to NEW_STATE` to carry a stable rejection into a stronger task.
The [rounding example](../examples/by_call.py) shows a complete gate.

The rule looks at the shape, sign, ordering or other simple
[properties of the arguments](../mosaic/call_facts.py). It may share
identical statements between the branches, after checking that choosing
each side in the generated syntax reproduces the corresponding body.
It can also keep the bodies in separate local functions. Review the
condition carefully. A condition that separates the observed cases can
still be wrong on other inputs. Test the patch on unseen examples.

**On a miss**, give the worker `next.json`. The worker edits just the
named function in an otherwise unchanged checkout. It only needs to
handle calls satisfying `use_your_body_when`. Run the saved `check`
argument array from that checkout. Mosaic verifies the request,
rechecks the original fallback, inserts the new body on the selected
side and tests the result on **every** original check. The contributed
file does not have to pass by itself. A rejected contribution has
`failed` test names and no solution patch. Keep the original state
and request available for another attempt.

The task lists the fewest **observed checks reached** by a condition
that can affect every failure of its fallback. This minimum ranges over
the profiled versions, supported single conditions, both orientations
and replacing the entire function. A failure repeated on several calls
may need only one changed call. A passing check can also visit the
new branch. The minimum does not prove that a suitable helper exists.
When `untried` is positive, a branch using existing versions may
still work. See the [trace argument](algorithm.md#learning-from-a-failing-call-sequence).

**Limits.** Use deterministic, value-based code and independent tests
that run in the current thread. Do not depend on object identity,
stack inspection, side effects, mutation or timing. Use an undecorated,
nonrecursive top-level function with one to six positional parameters,
a multiline body and the same signature and surrounding source across
versions. Keep other editable files unchanged. Use ordinary built-in
data. The profiler limits a run to 256 checks and 2,048 calls of
the target and requires every failed check to reach it. It considers
up to 12 compatible, completely measured versions in trace order,
including failed proposals, then the base if space remains.

The local report stores predicates, agreement groups for supported
scalar calls, test identifiers and evidence references. Small domains
can disclose inputs indirectly. A contributed file is stored locally.
Keep the ledger private. If an unexpected error prevents a test verdict,
inspect it before considering [source errors](#when-a-test-crashes-inside-the-code-under-repair).

### Combine outputs after an unsuccessful search

Two implementations can both fail, yet one can be correct whenever
the other overshoots. For a trusted pure Python function, try an
expression made from the minimum or maximum of their **results**.

```sh
mosaic rescue left.patch right.patch
# After a conclusive miss, also consider the programs rescue tried.
mosaic combine periods.py:duration
```

The function must have the same signature and surrounding file in each
version. Keep other editable files unchanged. Use a short synchronous,
undecorated function without recursion, global effects or nested
definitions. Each included body will run once on the same arguments,
even if the final expression uses its result several times. This can
increase execution time. Use only deterministic implementations without
side effects.

Mosaic looks for simple committed assertions, such as
`self.assertEqual(duration(-1, 2, 6), 2)` or
`assert duration(9, 2, 6) == 6`. Use a direct
`from periods import duration` in a collected test file. The extractor
uses syntax to identify examples. It cannot prove that an assertion was
reached or a name was never rebound. Check the saved `examples.json`.
For explicit examples, supply a JSON array as the next argument.

```json
[
  {"args": [-1, 2, 6], "expected": 2},
  {"args": [5, 2, 6], "expected": 5},
  {"args": [9, 2, 6], "expected": 6}
]
```

```sh
mosaic combine periods.py:duration limits.json
```

Use small, immutable positional arguments. Answers can be integers,
finite floats, strings, Booleans or one layer of these in a list or
tuple. Write tuples as `{"tuple": [1, 2]}`. All calls must share an outer
shape, and up to 256 calls and 2,048 positions fit in a panel.
Use exact types. The same expression must work at every position.

Mosaic replays the previous failure before trying to combine programs.
It observes at most 32 usable failed versions from that search in trace
order, on the examples in both orders. It skips unsupported versions and
reports the exclusions. It tries to use as few versions as possible.
`minimum_workers` is the smallest number of versions needed to fit the
examples when proved. It counts distinct implementations. An agent
can contribute several of them.

* **Passed** gives a Git patch after matching the examples and passing
  all original checks in two fresh runs. Review it, including its behavior
  where the examples offer no guidance. See the [archived case](../bench/LATTICE.md#installed-cli-replay).
* **Missing** gives `next.json` with a shortest conflict and the full
  conditions for one additional function. Its `check` array runs the
  next experiment on the worker's checkout. You can also use
  `mosaic combine periods.py:duration limits.json --worktree .`.
  The new implementation can satisfy the request without passing the
  suite itself. Only a fully tested result earns a patch.
* **Rejected** means the tested combinations did not pass the whole
  contract. This does not exclude a different formula passing it.

In `next.json`, `witness_cells` gives zero-based pairs of example index
and position within that example. `requirements` counts positions from
zero across the concatenated answers in `examples`. Each operator is
relative to the expected value. A scalar has one position. All positions
need comparable outputs. The [derivation](../bench/LATTICE.md#what-exactly-would-one-more-worker-have-to-do)
explains why the short conflict alone may be insufficient.

Use `--json` for a machine-readable result. `mosaic audit` accepts the
reported receipt and replays the decision from stored signs, the original
ledger and the confirmation records without running any worker. Keep the
combination directory private. It can contain saved example values and
a copy of the contributed source. Use `mosaic verify --patch FILE --repeat 2`
for a fresh test of a saved solution.

### Simplify integer functions

If the task specifies integer arguments, ask Mosaic to try to replace
the calls with a shorter expression.

```sh
mosaic combine periods.py:duration limits.json --simplify integers
```

Use `--simplify nonnegative` only when **every** argument is guaranteed
to be a nonnegative integer. A few examples cannot establish this.
The proof assumes all arguments are supplied, ordinary Python `int`
values, standard builtins and sufficient resources. It covers the
result for the declared inputs. It gives no guarantee for other inputs
or for the intended specification beyond the tests.

The checker handles small functions with local assignments, addition,
subtraction and branches on integer inequalities. It tries to show that
each result agrees with a short expression on *every* branch. The
receipt stores the arithmetic behind each contradiction. If this fails,
Mosaic can still try the original combination. Use `mosaic audit` on
the receipt to replay the decision. An [independent example check](../bench/LATTICE.md#can-the-three-calls-be-eliminated)
shows how to verify a saved proof without running the programs.

### Custom commands

For other runners, write a contract directly. This example assumes the
repository has two Node.js check scripts.

```json
{
  "version": 1,
  "goal": "Load and save empty records without changing nonempty ones",
  "paths": ["src/load.js", "src/save.js"],
  "checks": {
    "empty": ["node", "checks/empty.js"],
    "roundtrip": ["node", "checks/roundtrip.js"]
  },
  "timeout": 45
}
```

A command runs as an argument vector in a fresh base copy with the
proposed files overlaid. Exit 0 is pass, 1 is a failed behavior and other
exits are indeterminate. Adapt runners that use 1 for infrastructure
failures. Commands cannot rely on each other's side effects. Tests must
leave edited source files alone.

An expensive suite can use one process to emit a map of verdicts. Use the
following field for a batch. It can coexist with `checks` when the names
are disjoint.

```json
{
  "probe": {
    "names": ["empty", "roundtrip"],
    "argv": ["{python}", "-B", "checks/probe.py"]
  }
}
```

Write exactly one object such as `{"empty":false,"roundtrip":true}` to
stdout and exit 0. Every value must be a JSON boolean. Keep the combined
diagnostics small. The probe rejects truncation, duplicate names and
missing or extra results. `{python}` stands for the interpreter running
Mosaic. The runner receives a minimal environment. Install dependencies
in that interpreter or use a specific executable in the command.

If an individual command is expensive, list it in a top-level `defer`
array, for example `"defer": ["roundtrip"]`. The base, a possible pass,
fresh confirmations, explicit verification and certification still run
the whole contract. An early failure can defer later commands. Mosaic
records missing observations separately and runs them if needed to
establish the nearest witness or its incompatibility. The trace records
those extra measurements under `resolve`. A `decision.check` names a
single requested command. Without that field the runner tries the rest
of the row. A candidate can stay partially measured when the other tests
can no longer change the answer. Additional checks on the same tree take
time without consuming another candidate. Partial feedback can change
search order.

Optional `requires` declares hard dependencies between **changed paths**.
For example, `{"src/load.js":["src/save.js"]}` requires an edit to
`save.js` whenever a candidate changes `load.js`. Both paths must be
editable. Use this only if the contract really requires joint changes.
Set `epoch` to a new string in a new task when an external fixture,
interpreter, service or dependency has changed.

### Choose a subset of the commit

If an unrelated submodule, symlink or large directory prevents a full
checkout, add `"support": ["src", "tests", "pyproject.toml"]` to the task.
Mosaic copies the editable paths plus those exact tracked files and
directory trees. Each support entry must resolve to tracked input. Use
repository-relative names without wildcards or trailing slashes. An empty
list copies only the editable files. Omitting `support` keeps the default
full checkout. Symlinks and submodules inside the selected scope remain
unsupported.

For discovery, repeat `--support` for each directory or file, including
the tests. For example, in a package with source and tests in separate
directories, run

```sh
mosaic discover --path src/pages.py --support src --support tests \
  --goal 'Clamp negative page arguments' > task.json
```

The support list is part of the task identity. Include every file needed
by the checker or worker. A separately supplied certification task can
load additional test fixtures from the same commit. Snapshot imports
capture only the declared editable paths. A reduced checkout limits file
copying. It does not restrict what a process can read elsewhere.

### Reuse a check across different programs

For independently testable components, `isolate` assigns particular
commands to strict subsets of the editable paths. For a reader check
the candidate reader can be tested against the original writer, and
vice versa. A third check must run on the actual combination. This
defines **additional compatibility requirements**. Leave a check
unscoped if it only needs to work after a coordinated migration.

```json
{
  "version": 1,
  "goal": "Read and write the new records while supporting the original format",
  "paths": ["reader.py", "writer.py"],
  "checks": {
    "read_old": ["{python}", "-B", "test_records.py", "read_old"],
    "write_old": ["{python}", "-B", "test_records.py", "write_old"],
    "together": ["{python}", "-B", "test_records.py", "roundtrip"]
  },
  "isolate": {
    "read_old": ["reader.py"],
    "write_old": ["writer.py"]
  },
  "defer": ["together"]
}
```

Use `mosaic recover --reuse`. Each scoped command sees only the named
candidate files over the original base. Every other path retains its
original content or absence. A check can reuse a real execution in this
search if its entire scoped input is identical. Unscoped commands and
batch probes always see the integrated candidate. At least one is
required. A failing component can defer the round trip in this example.
A passing combination must actually pass it.

The adaptive planner can [join compatible observations](algorithm.md#joining-isolated-checks).
The report names the source observations under `shared`. Inspect
`cost.shared_checks` for the number of commands reused within the
search and `cost.cache_hits` for complete prior measurements. The
base and final confirmations execute all checks afresh. Cross-program
sharing needs deterministic commands, stable external dependencies
and the same precautions as whole-program reuse. An external service,
clock or file outside the checkout can still change independently.
Change the task `epoch` when any such input changes.

### Follow a change through a Python interface

For a new task, you can combine file selection and optional Python
propagation. This [Django replay](../bench/SELECTED.md) uses the same
file from three patches that also changed tests.

```sh
mosaic rescue a.patch b.patch c.patch --only django/forms/formsets.py --propagate
```

To add propagation after a miss, keep the ledger and run
`mosaic recover --reuse --propagate --budget 12`. You can also set `"propagate": true`
in a `drive` plan. Several operations use two distinct input versions. When
a check has never passed, adaptive search can try a default observed on
a called function in a matching forwarding wrapper. It can also replace a
raise with a simple return already present under the same guard later
in the function. When two guards at one location have complementary
results, Mosaic can also combine their categories. If the guarded line
is a default assignment followed by a conditional overwrite, it can
protect only the default and let the later calculation run.
The same option can try an identical keyword at two calls when different
programs show complementary gains. If a check has no observed pass, it
can also try keeping a proposed conversion without its condition, with
support from another attempted change of the same variable. An insertion
can overwrite a field that another edit in the same program populated.
A changed read of that field can prompt a trial without the overwrite.
That last rule can use just one donor. These operations are hypotheses.
Check the `keyword`, `lift` and `overwrite` decisions in the trace and
inspect the resulting patch for behavior your tests did not cover.

Two distinct failed versions can also share a literal keyword at the
**same** call and disagree elsewhere. When they cover the contract
between them with a gain in each direction, `repeat_keyword` can try
that argument on a second call in the same function. Both assignments
must call the same named function and write to the same destination.
Mosaic keeps the original insertion and tests the new use. A keyword
can be legal in both places and still be wrong in one.

Inspect `propagated` in the report for the affected locations and source
versions. The [Requests study](../bench/GUARDS.md) tests this case.

This option expands the candidate space even if an evidence-directed
proposal is unavailable. Name matching and duplicated conditions can be
misleading. Keep a separate acceptance check. [The experiments](../bench/PROPAGATION.md)
preserve an answer that passed the first grade and failed a later one.

### Recover from conflicting function implementations

When two workers wrote different bodies for the same Python function,
try the following in a trusted repository with committed checks.

```sh
mosaic rescue first.patch second.patch --compose --budget 8
```

For an existing task, use `mosaic recover --compose --budget 8` or set
`"compose": true` in a `drive` plan. The option uses the full adaptive
search. Omit `--quick` in `rescue`.

If two versions differ in one expression, Mosaic can reuse a condition
already present elsewhere in the function. For example, both versions
of a page counter have `if allow_empty and not items`. One returns
`(items + 7) // 8` and the other `(items + 8) // 8`. The first
gets the empty case wrong when a page is required. The second adds
a page to a full booklet. Mosaic can try the following.

```python
return (items + (8 if not items else 7)) // 8
```

The report identifies the condition and the two sources. Repeating a
truth test or comparison can have effects on custom objects. Check that
the argument is stable, that the condition is meaningful at the new
location and that both branches are correct beyond the supplied tests.

A worker that mishandles ordinary inputs can still
have the right response to an empty sequence. Mosaic can keep the
other worker's implementation and insert that early return. It can
also reuse a normalization of the same argument or change the
strictness of a comparison using a bound from a peer.

If only one operand changes, Mosaic can also try a minimum or maximum.
For example, a request count and a version adding a batch size suggest
using the batch size as a bound. The operation can be new. This is a
proposal to test, with no assumed order on your application's data.
Review equal values of different types and any overloaded comparisons.

With **one distinct complete attempt**, use the same flag.

```sh
mosaic rescue attempt.patch --compose
```

For a single changed Python file, Mosaic can try one-step adjustments
to an edited condition, index, slice, range or return expression. When
a failed adjustment fixes a previously failing check, the early search
can use both versions to infer a condition or limit. The adjustment
is a search trial. The gate and the attribution still see **one** input.
Use `--budget 16` or more to leave room for up to eight early proposals.
A smaller budget works too. The [offline example](../examples/from_one.py)
uses eight. This search is experimental. Inspect arithmetic, types,
comparisons and changed iteration counts before adoption.

Open `compositions` in the report for the host implementation, the
provider of each operation and its original location. The
[search rules](algorithm.md#combining-competing-function-bodies)
add complete alternatives to the local search. They require no test
instrumentation. Each proposed program still has to pass the complete
contract. Include cases where a new guard could suppress good behavior
in your independent gate.

### Use test coverage to choose edits

A test that stops on the first error may reveal its next dependency
only after you fix the first one. Add `--coverage` to watch which
editable functions each test visits.

```sh
mosaic rescue --coverage --worktree ../first --worktree ../second
```

If none of the inputs improves on the base, Mosaic can trace the
starting program. It tries changes in different regions at once.
When a trial fails and part of the program remains unseen, it can
trace that trial too. [This phase](algorithm.md#when-a-failing-test-reaches-new-code)
uses at most four profiles. Each profile is a separate execution
and can be slower than an ordinary test. The regular transfer search
below can request additional profiles. Choose either coverage or
`--quick` in `rescue`. Quick search can skip initial verdicts.

A single failing check can hide several broken steps.
[Following the same check](algorithm.md#one-test-can-hide-a-sequence-of-defects)
can use up to 16 profiles offline, even when the exit status never
changes. If the handoff contains `progress`, its locations refer to
edits in newly visited regions relative to the base. Use them as leads.
The witness still fails the named check.

For a task already in the ledger, use

```sh
mosaic recover --coverage --budget 8
```

Tasks generated with `discover` already support this option. Mosaic first
runs ordinary checks. If two versions each pass something the other
fails, Mosaic can run an extra instrumented batch probe for each. It
uses these observations to try moving groups of edits between versions.
It skips a profile when the remaining evidence cannot change the next
proposal. This includes a pair where the only possible transfer would
recreate the other input. [See the measured tradeoff](../bench/LAZY.md).
It spends any remaining proposal budget on the usual search. The profile
calls count toward test time and process totals. They do not use a
proposal or call a model. The plan option `"coverage": true` enables this
step during `drive`.

For Python, the same option lets Mosaic copy a simple expression
between two edited assignments to the same target. This can help when
an input fixes one behavior and every input misses a related one. The
[assignment example](../bench/ANALOGY.md) shows the measured costs.
Check `assignments` for the originating edits and `trace` for which
test evidence prompted the move.

Mosaic can also simplify a Python conditional that multiple failed
versions edited. See `branches` for the supporting edits and `trace` for
the decision. When a repair keeps only code from the base, it can have
an empty `donors` map. The [filter example](../bench/CHALLENGES.md)
shows why a separate acceptance check matters.

Profiling is opt-in. The built-in adapter observes line events during each
test on the current thread. Import-time code and other processes can be
invisible. A profile error or a change in verdict discards that hint.
Inspect `profiles` in the report for the reason and observation ID. Normal
checks still decide every answer. The [Django example](../bench/EXPOSURE.md)
includes failures and the cost of collecting coverage.

A custom batch probe can opt in by reading `MOSAIC_COVERAGE`. This variable
is present only on the extra execution and contains JSON with `names` in
bit order and the editable `paths`. For example, with names `["parse",
"format"]`, a probe can print

```json
{"checks":{"parse":true,"format":false},"hits":{"src/text.py":{"12":1,"17":2,"20":3}}}
```

Line numbers are one-based strings. A positive integer mask records the
tests that visited each line. Here both tests reached line 20. Include
only files in `paths`. Outside this extra execution, print just the
usual check map. A profile can contain up to 4 MB. No variable values
or test input strings are needed. Commands in `checks` still run
normally. Only `probe` contributes line evidence.

## 2. Record the attempts

```sh
mosaic snapshot red --worktree ../red --label midway
mosaic snapshot red --worktree ../red --label final
mosaic snapshot blue --ref agent/blue
mosaic snapshot green --patch ../green.patch
mosaic inspect
```

A worktree or Git ref contributes the declared files only. Missing files
are deletions. A patch is applied with Git and changes outside the list are
rejected. Record separate independent attempts with distinct run names.
Use the same name with multiple labels for the history of one attempt.
Store one state directory per task. Global options come before the command.

```sh
mosaic --state ../trial init task.json --repo . --base HEAD
mosaic --state ../trial snapshot red --worktree ../red
```

For two people working from the same commit and contract, transfer source
snapshots using a reviewed local bundle. Inspect it for sensitive code.

```sh
mosaic --state ../trial export > ../peer.json
mosaic import ../peer.json --prefix collaborator
```

Repeated import with the same prefix preserves the existing records.
Imported measurements never substitute for your own checks. To strengthen
a contract, initialize a new state on the same commit with the same paths,
then run `mosaic --state ../revised import ../peer.json --prefix first --retest`.
Keep the original report. The new state uses fresh check results.

## 3. Recover and inspect

```sh
mosaic recover --budget 24 --seed 0 --repeat 2
```

The initial base and individual replays are mandatory for a recovery claim.
The budget counts additional newly tested, distinct trees, including
reduction. `--no-reduce` stops at the first passing tree. `--seconds` is
a soft deadline checked between proposals. Input checks and fresh
confirmations can exceed it. Each command has its own timeout.

Use `--reuse` to continue on the same evidence. Unchanged input, candidate
and reduction checks can be reused without consuming fresh queries.
When another worker has contributed snapshots, Mosaic also reindexes up
to 256 unsuccessful experiments from the preceding search. It matches
edits by source location and content, rerenders the combined tree and
requires the recorded bytes and test fingerprint. These observations can
guide a new search before it asks another question.

Mosaic keeps the latest confirmed recovery for each test environment.
A cheaper search can end in a miss without losing that solution. If the
edits still produce the same bytes in the current pool, `--reuse` can
nominate it again at zero additional proposals, even with `--budget 0`.
A passing input always takes precedence. The harness rechecks the final patch in fresh
workspaces. A changed environment, contradictory observation or missing
edit can prevent reuse. See `cost.retained_trials` and the
`carried_from` report ID. A standalone `verify` pass has no reconstruction
history and cannot supply this shortcut. Older ledgers start tracking
recoveries as searches publish them. Mosaic does not scan past reports.

Mosaic reruns the base and the final output. The cache key includes the
commit and contract, interpreter, platform, PATH, and absolute file
arguments. Mosaic compares that identity before and after each command.
A changed test input stops the run before the result enters the cache.
It cannot detect every change inside an imported library or service, or
a file changed and restored within one invocation. Set a new `epoch` for
these dependencies.

**Upgrading an older ledger.** Reports produced before the per-command
identity checks remain available for offline audit. Their measurements
will be recomputed before live reuse. Recover again to get a current
handoff or certification. A new measurement that contradicts a different
input, improves the witness or disproves a claimed conflict also retires
the old handoff. Capture any new implementation as a snapshot before
recovering.

Set `R` to the printed result directory. To review a proposed solution, run

```sh
mosaic audit "$R/report.json"
mosaic verify --patch "$R/solution.patch" --repeat 2
mosaic certify "$R/report.json" --gate acceptance.json > receipt.json
git apply --check "$R/solution.patch"
```

The gate is another version 1 task with the same paths and hard dependencies
and different commands. It must reject the base. It replays every distinct
recorded input and the proposed tree. A fresh gate failure stops certification.
It does not influence the sealed search. Review the patch and use your
usual CI and merge process. Mosaic never applies it to your source checkout.

For a long gate, [give the certification a checkpoint name](certification.md).
After an interruption you can inspect what finished, reuse completed
original-input measurements and reconfirm the base and proposed patch.

`audit` reads the original result folder and the same ledger. It checks
content identifiers, origin records, decisions, candidate bytes and
confirmations without launching code. For a timed run it replays the
point where the search stopped. It cannot independently measure the
original elapsed time. Older timed reports lack that stopping point.
Their audits check the evidence for the handoff and return
`decision_replay: false`. Keep the original folder name. Local records
detect unintentional drift and assume a trusted machine.

For a combined function, `certify` identifies the generated report,
the original search and the programs used in the winning expression.
`contributors.submitted_by` maps each program to any matching original
runs. A search trial can have no submitter. If a worker supplied a new
helper, the certificate makes no claim of success over an entirely
failed pool. The helper may only have been tested inside the combination.
The original search earns no votes from a later combination.

For a source search solution or a handoff witness, `audit` assigns each source edit
to one run in `contributors.by_run`. `certify` includes the same assignment
for a solution. Each value lists edit IDs in the report's `donors` map.
When `minimum_cardinality` is true, no smaller group of recorded runs
supplied all these edits. Otherwise this is one sufficient group found
within a work limit. One run can contribute through several abandoned
snapshots or observed files. A base-only rewrite needs zero donors.
This measures the derivation in the report. A different patch or
derivation could need fewer runs, and run labels do not establish
independent authorship.

## 4. Add a counterexample without losing earlier work

When a separate gate rejects a proposed solution, you can ask Mosaic
to turn the observed failures into a new task.

```sh
mosaic certify "$R/report.json" --gate acceptance.json --refine-to .mosaic/revised
# On a stable rejection the exit code is 1. Check for a refinement in the receipt.
mosaic --state .mosaic/revised recover --reuse --budget 24
```

Use individual gate commands, the same checked-out files
and environment epoch, at least two confirmations and an unused destination.
The gate must reject the base. An accepted solution, an unavailable check
or disagreeing measurements of the same program leave no new state. The
original report stays intact. If a gate name already exists in the task,
Mosaic prefixes the new name with `gate/` until it is distinct. The
receipt maps the new names back to the originals under `gate_names`.

For every graded program that passed the public checks and failed the
gate, Mosaic records the gate checks that rejected it. It selects commands
that collectively reject all these observed false positives. The receipt's
`refinement` lists those programs in `blocked` and the selected `checks`.
`minimum_cardinality` means that no smaller subset of these commands covers
those rows. A bounded search can return a valid cover without proving
optimality. Other programs can still pass the reduced checks and fail the
original gate. Reserve a fresh gate for the next independent evaluation.

### Supply checks manually

Suppose the proposed patch passes the issue checks and then fails an
extra regression. Put a reviewed command for that behavior in
`counterexample.json`. Use a name that is new to the task.

```json
{
  "file default called once": ["{python}", "-B", "checks/file_default.py"]
}
```

The script must be present in the pinned commit or supplied as an
absolute argument. Create a new state and run the strengthened contract.

```sh
mosaic extend "$R/report.json" --checks counterexample.json --to .mosaic/revised
mosaic --state .mosaic/revised recover --reuse --budget 24
```

The parent report must be current, stable and auditable. The new state
keeps the original Git base, checks, snapshots, worker identities and
available cost records. It adds individual commands, marked for deferred
execution. The original state remains usable. Use a new directory each
time. Treat both states as private.

Only an observed failure can cross the change of contract. An old failure
still fails the larger contract. New behaviors are unknown, and the
solver can run them to resolve a possible witness or conflict. The child
stores the parent report and checks the source of every inherited verdict.
`cost.inherited_rejections` counts the imported failures used by this
search. With no `--reuse`, the child measures its own rows from scratch.

When `certify --refine-to` promotes a check, the new state also keeps
its measured column for the graded programs. A public pass that this
check rejected can now supply a failure. If a public probe crashed,
its entire result remains unknown. A separate, promoted check can still
reject those exact bytes. When those unknowns could change the choice
of witness or the conflict, Mosaic retries the full program. An unresolved
retry cannot supply a negative conclusion. Without `--reuse` the child
executes its own checks.

No pass transfers to the new task. The base and final exported
patch still run in full. Once used in search, the additional command can
no longer serve as an independent certification gate. Reserve other
checks for final review. The [RuboCop example](../bench/CROSS_LANGUAGE.md)
shows why a new check can change a solution into a small executable task.

## 5. Handle an unsuccessful search

Check `status` before starting a worker. An inconclusive search can
have a provisional witness and still lack a sound handoff. When a command
fails to return a verdict, the base is broken or a confirmation changes
the verdict, look for `recheck.json`. Its `programs` list contains the
evidence number, tree identity and two command arrays for each affected
program. Inspect the diagnostic and rerun **only the recorded bytes**
with the current checker.

```sh
mosaic inspect --evidence EVIDENCE_NUMBER
mosaic verify --tree TREE_ID --repeat 2
```

The receipt uses the same state path. Verification appends measurements
and never edits the recorded report. Run recovery again after diagnosing
the cause. A deadline can also leave no measurement to retry. Increase
the time allowance in that case. On earlier releases a provisional
`next.json` may still be present after an inconclusive run. Mosaic
refuses to launch a worker from it.

For a stable unsuccessful search, `next.json` gives the witness tree,
behaviors to fix, behaviors to preserve,
a set that was never jointly satisfied, and runnable commands. Its scope
matters. `observed` means the current evidence alone supports the finding.
`enumerated` covers the finite compatible combinations under this
decomposition. A new edit can change either conclusion.

For [isolated commands](algorithm.md#joining-isolated-checks), look for
an optional `scope_certificate`. Even with `scope: observed`, its
`minimum_missing.count` can prove how many failures are unavoidable
over all available edits. Its `conflict.checks` can prove which checks
cannot pass together. Either claim may be absent. The nearest witness
is one way to achieve the count. Another witness may need different
fixes. See the [proof and limits](algorithm.md#proving-a-limit-without-running-every-combination).

```sh
mosaic audit "$R/report.json"
mosaic reproduce "$R/next.json"
```

`reproduce` audits the card, reapplies its witness in a clean copy and
runs the full contract. Exit 0 means the recorded failure reproduced.
The receipt includes the new observation number and command cost.
This adds evidence to the ledger. It leaves the checkout alone and
starts no worker. Use `--check NAME` to focus on another missing behavior.
All checks still run so the worker knows what to preserve.

Look at `contrast`. Its default check is the first missing member of
the incompatible set. If a measured program passed that check,
`alternative` gives its tree, measured gains, losses and any preserved
checks it skipped. Retrieve those historical bytes with
`mosaic inspect --tree TREE_ID`. A lower and upper bound of 1 means
that, among the measured alternatives, the best way to gain this check
lost exactly one of the checks the witness passed. An unmeasured check
never counts as a gain. [How the bounds work](algorithm.md#what-would-a-fix-cost).

The receipt also lists `examples.by_tree`. These historical trees
collectively demonstrate every missing check that any eligible version
passed. Each name appears once. Inspect the named trees and compare them
with the witness. `minimum_cardinality` is true only when Mosaic proved
the example count minimal. The worker receives this map in its resume
data. A single tree combining these behaviors may still be missing.

To [preview and share actual examples](agents.md#show-a-resumed-worker-how-a-missing-check-once-passed)
with a trusted worker, use `--example-bytes 4096` on `reproduce` or
`run --from-next`. The preview includes private Git patches. The byte
budget makes a fresh selection from fully measured trees. It can differ
from the fewest-tree cover in `examples.by_tree`.

To inspect a smaller change that exhibits the tradeoff, run

```sh
mosaic reproduce "$R/next.json" --pair --check "empty input"
```

Omit `--check` to use the default missing behavior. `pair.before` has
the same public verdicts as the witness. `pair.after` passes the chosen
check. Among completely measured programs in this report, Mosaic first
minimizes lost checks, then the number of added and removed edit IDs.
It rechecks both programs and verifies that Git transforms one into the
other exactly. The command runs at most two more complete evaluations
than ordinary reproduction. A changed verdict invalidates the comparison.

The JSON contains the actual source diff in `pair.patch`. Keep it private.
Apply that diff only to `pair.before`. You can retrieve the starting patch
relative to the original commit using `mosaic inspect --tree TREE_ID`.
Review `gains` and `losses` together. This example can break a working
behavior. If either endpoint is unavailable, the command returns
`"pair": null`. See the
[comparison and its limits](../bench/HANDOFF.md#isolate-a-change).

For example, an agent might have repaired empty input by breaking
round trips. Its earlier code is a useful example of half the solution.
If only skipped checks could hide a gain, the status is `unmeasured`.
If every eligible version failed the check, it is `not_observed`.
Either case leaves room for a new edit.

To authorize a worker after reviewing the evidence, run

```sh
mosaic run --from-next "$R/next.json" retry -- my-agent '{task}'
mosaic recover --reuse --budget 16
```

The worker starts from the witness after a fresh replay. If an earlier
verification already passed under this contract, inspect that tree and
verify its patch before spending another attempt. A new search, new
inputs or changed observations can retire the card. Historical reports
remain available for offline audit. Inspect command output with
`mosaic inspect --evidence NUMBER`. The report lists these numbers.

| Recovery exit | Meaning |
| --- | --- |
| 0 | Base already passes, an input was selected, or a new proposal passed |
| 1 | Search stopped with work remaining |
| 2 | Invalid input, incomplete evidence, broken base or unstable result |

Inspect the JSON status as well. `inconclusive` is a diagnostic result.
An observed witness in that report cannot certify impossibility.

## Boundaries

Use regular Git files. The selected checkout is limited to 256 MB and each editable
file to 2 MB. The search accepts up to 1,024 distinct original text edits.
Symlinks, submodules, executable-mode changes, arbitrary binary edits and
certain unusual path names are unsupported. Tracked environment files
and Mosaic state are omitted. Tests do not receive the parent Git history,
untracked dependencies or the contents of a dirty working directory.

## Tell Mosaic how close an incorrect output came

For a custom batch probe, set `"distance": true` inside the `probe`
object in your task. Pin this contract when initializing a fresh state.

```json
{
  "version": 1,
  "goal": "Produce the expected count and keep the return type",
  "paths": ["counter.py"],
  "probe": {
    "argv": ["{python}", "check.py"],
    "names": ["count", "type"],
    "distance": true
  }
}
```

The checker should emit one JSON object like this one.

```json
{"checks":{"count":false,"type":true},"distance":{"count":7,"type":0}}
```

Use a smaller nonnegative integer for a closer result, up to 10,000.
For example, use the absolute count error capped at 10,000. Every check
always needs a Boolean. The optional distance map must cover all named
checks to help search. Omitting the map leaves verdicts intact. If your
checker only outputs Booleans, leave the flag out and keep using the
ordinary flat object. A bad hint can delay a repair. See the
[ranking and limits](algorithm.md#distances-on-failing-checks).
