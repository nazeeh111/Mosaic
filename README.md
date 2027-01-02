# Mosaic

**Recover a Git patch from failed coding agents, or hand the next agent
a failing case it can run.**

Mosaic records work as it happens, including edits an agent later
reverts. It tests the base and each distinct attempt, then tries new
combinations of edits. **Recovery makes zero model calls.** Running
an agent is a separate, explicit step that can cost money.

Mosaic is experimental. It keeps results in a local ledger and leaves
your working files alone. Test commands and workers execute code.
Use trusted projects or provide your own [isolation](SECURITY.md).

[Agent integrations](#connect-an-agent) · [Evidence](#what-the-experiments-show) · [Reproduction guide](CONTINUE.md)

## Try it offline

With Git and Python 3.11 or later, run

```sh
git clone https://github.com/nazeeh111/Mosaic.git
cd Mosaic
python3 -B examples/quickstart.py --keep work/trial
```

The first scripted worker fixes negative offsets. The second fixes
negative counts. Both break the return type. Mosaic keeps the two
useful changes and drops the shared mistake. The demo applies the patch
in its own sample repository and checks **224 input pairs twice**.
Inspect `work/trial/certificate.json`, or omit `--keep work/trial` to run without
keeping files. No API key is needed.

What if **every check fails on every attempt**? Try the [CSV migration](examples/migration.py).

```sh
python3 -B examples/migration.py
```

Both patches leave 12 fields broken. Mosaic runs group experiments,
learns which choices can work together and checks a new combination.
A separate test exercises all 4,096 subsets of fields. This example
is constructed to have a solution among its edits.

## Use your repository

Install the `mosaic` command from this checkout in a virtual environment.
The package is `mosaic-recovery`. Git is required. The default runtime
uses Python's standard library.

```sh
python3 -m pip install .
```

In a trusted Git repository with failing committed Python tests, give
Mosaic the attempts you have. It discovers the tests, identifies changed
files, tries a repair, confirms it twice, and audits the evidence.

```sh
mosaic rescue ../first.patch ../second.patch
```

If a patch also changes tests, explicitly [select the source
files](docs/usage.md#select-files-from-mixed-attempts). The original
tests stay in place.

```sh
mosaic rescue first.patch second.patch --only src/parser.py
```

**Did a fix break something that used to work?** Try
[`--preserve`](docs/usage.md#keep-a-fix-that-broke-another-behavior).
Mosaic can restore an old operation only where it is needed, including
inside a method.

```sh
mosaic rescue attempt.patch --preserve
```

If two conditions fit the same evidence, Mosaic offers a command to
test the alternative and look for a call where the answers differ.
In the [shipping example](examples/preserve.py), both repairs pass
the suite. They disagree about whether a member pays for an empty
order. One answer from the reviewer becomes an executable check.

```sh
python3 -B examples/preserve.py
```

When the attempts disagree inside a Python function, try
[`--compose`](docs/usage.md#recover-from-conflicting-function-implementations).
It can use a condition already in the code to choose between two
expressions, even if both edits touch the same line.

Only one failed attempt? `mosaic rescue attempt.patch --compose` can
try changing an edited boundary. A trial that fixes one check and
breaks another can teach Mosaic which limit to try. See it offline
with `python3 -B examples/from_one.py`.

When two failed versions agree on part of a Python change, try
`--propagate`. It can [repeat an argument at a related call](bench/SELECTED.md)
that no worker edited. Review that new use independently.

If agents left changes in Git worktrees, point Mosaic at their roots.
It can recover a version still staged after a worker rewrote the file.

```sh
mosaic rescue --base main --worktree ../agent-a --worktree ../agent-b
```

Use `--worktree .` for the current repository. Only tracked changes enter
the [worktree search](docs/usage.md#recover-uncommitted-work).
The exported patch applies to the committed base. Review it in a clean
checkout.

For branches, specify the shared starting commit. Mosaic reads the
intermediate commits, including ones the agent undid.

```sh
mosaic rescue --base main --branch attempt-a --branch attempt-b --runner pytest
```

To let a worker fill a gap, [run it only on a verified miss](docs/usage.md#run-a-worker-only-if-recovery-misses).
Put the worker command last. It can use a paid provider if you configure one.

```sh
mosaic rescue first.patch second.patch --coverage --then my-agent '{task}'
```

Try that handoff offline with `python3 -B examples/handoff.py`. Every
submitted version fails one test. A later worker adds the missing
operation, breaks an earlier step and undoes its work. Mosaic recovers
the combined repair and checks 780 more input lists twice.

If a single test compares a whole list, tuple or dictionary, Mosaic
can use [which positions differ](docs/usage.md#one-failing-equality)
to plan its next edit. The test stays intact.

A bug can crash a test before its first assertion. After inspecting
the failure, use [`--source-errors`](docs/usage.md#when-a-test-crashes-inside-the-code-under-repair)
to count supported exceptions in editable functions as failed checks.

When every attempt fails the same checks, add
[`--coverage`](docs/usage.md#use-test-coverage-to-choose-edits).
Mosaic can see a test reach new code even when it still fails.

Long history or slow suite? Add `--quick --budget 64`. Mosaic can try
repairs before checking every submitted version. It records how many
remain ungraded. See [how to verify them later](docs/usage.md#try-a-repair-before-testing-every-snapshot).

Install the optional adapter with `python3 -m pip install '.[pytest]'`
for the pytest example. The default runner is `unittest`.
The command uses `tests/` and leaves your working files untouched.
Use a fresh `--state` directory when changing tasks. See
[one-command recovery](docs/usage.md#one-command-recovery) for details.

| Outcome | What you get |
| --- | --- |
| A submitted or reconstructed program passed | A Git patch to review and [test independently](docs/usage.md#4-add-a-counterexample-without-losing-earlier-work). |
| A stable search missed | A witness patch and an executable `next.json` showing which behaviors to fix and preserve. |
| A checker crashed or confirmations disagreed | A diagnostic with [recheck commands](docs/usage.md#5-handle-an-unsuccessful-search) when available. |

A conflict normally covers the observations. Exhaustive search or a
[proof from isolated checks](docs/algorithm.md#proving-a-limit-without-running-every-combination)
can extend a finding to the available edits. A new edit can still fix the issue.

## When the same test fails for everyone

For a pure Python function, let Mosaic choose which version to run
for each call. It can use an ordinary unittest or pytest suite, even
if a single test checks many calls and contains no literal answers.

```sh
mosaic rescue first.patch second.patch --by-call
```

After an unsuccessful source search, Mosaic watches calls in the
failing tests. A new branch must change a choice that could affect
each failure. It tries up to six branches and confirms a passing patch
twice with tracing off. On a miss, the [next task](docs/usage.md#choose-a-version-at-each-call)
can ask for just one branch and supply the other automatically.

Try `python3 -B examples/by_call.py`. Both rounding functions fail
the same test. A [separate gate](docs/usage.md#choose-a-version-at-each-call)
rejects the base and both submissions, then checks the repair against
decimal rounding on 200,001 amounts twice.

## When even the search failed

For a pure Python function with comparable outputs, try the
[failed implementations together](docs/usage.md#combine-outputs-after-an-unsuccessful-search).

```sh
mosaic combine periods.py:duration
```

Mosaic reads literal examples from the committed tests. It can combine
the original versions with an unsuccessful program from its own search.
When no expression of minima and maxima can fit the examples, it gives
the next worker [the exact conditions](bench/LATTICE.md#what-exactly-would-one-more-worker-have-to-do)
that would make a fit possible. The full tests still decide acceptance.

On [one archived problem](bench/LATTICE.md#can-the-three-calls-be-eliminated),
two failed submissions and one failed search trial yielded a working
function. With an explicit nonnegative integer contract, Mosaic
[reduced the three calls to two expressions](docs/usage.md#simplify-integer-functions)
and saved a checkable proof that the answers agree on that domain.

## When two solutions pass

Run [`mosaic challenge --review`](docs/challenge.md) after recovery
to look for a small call where passing solutions disagree. With a single
pass, Mosaic compares it with the failing base. Choose the intended result
to create a new task with that check, or skip it.
To look for another passing combination, use `mosaic challenge --explore 4 --review`.
Choose an answer to get a [checked patch and a stronger task](docs/challenge.md#look-for-a-second-passing-repair).
You can also compare trusted Git revisions directly and export a test.

```sh
mosaic challenge --git HEAD~1 HEAD --review
```

## Connect an agent

* [Wrap an existing CLI](docs/agents.md#wrap-a-command) or
  [run a bounded team](docs/agents.md#drive-a-bounded-team).
  A worker can call `mosaic checkpoint before-revert`.
* [Get feedback while a worker is still editing](docs/agents.md#ask-for-an-experiment).
  With `mosaic run --feedback 2`, a worker can ask which predictions
  failed and get a tested patch built from several attempts. Try
  `python3 -B examples/quickstart.py --live` offline.
* [Connect Codex through MCP](docs/agents.md#give-a-worker-two-mcp-tools).
  With the current checkout installed and a compatible Codex CLI on
  `PATH`, run `python3 -B examples/quickstart.py --codex-mcp`.
  Both workers undo their edits before the first poll. Only their
  checkpoints survive. The scripted client starts no model turn.
* [Import archived runs](docs/agents.md#import-existing-archives) or
  [recover abandoned Git commits](docs/agents.md#recover-commits-that-an-agent-reverted).
  Recovered file displays retain their own provenance.
* Use [pytest](docs/usage.md#pytest-projects) or
  [custom commands](docs/usage.md#custom-commands) for another language.
  [Learn from earlier tasks](docs/agents.md#learn-from-an-unresolved-run)
  with a private, optional memory directory.

## What the experiments show

| Question | Observed result | Limitation |
| --- | --- | --- |
| Can Mosaic salvage rejected repairs? | [Django 11206](bench/OFFSETS.md#independent-gate-results) passed 8,192 fresh comparisons. A [wider repair](bench/OFFSETS.md#wider-result-and-transfer-limits) fixed three later counterexamples and matched all 40,352 comparisons. | One development case. The wider rule followed reference inspection and solved no further MBPP+ tasks. |
| Can a branch avoid a worker's failures? | On [955 screened groups](bench/SWITCH.md#results), one condition passed additional checks in 106 groups. A worker plus a simple fallback passed in 87. | Overlapping groups on 26 tasks. The 106 successes cover nine functions. Forty-six public fits failed further checks. |
| Did the branch result transfer? | On [63 new MBPP+ pools](bench/SWITCH.md#reserved-results-on-mbpp), one condition recovered 1. A worker with a simple fallback recovered 5. | All accepted programs solved tasks that also had a passing submission outside the failed pool. |
| What if the fix broke an older behavior? | On [25 distinct Django and SymPy regressions](bench/PCRR.md#independent-execution-of-the-sealed-patches), structural repair with a trace passed the complete contract twice for 9, structure alone for 5 and reduction for 4. | Two-project development sample with known failing tests. Sixteen searches missed. [Broader tests](bench/PCRR_TRANSFER.md#broader-behavior-results) found differences on all 4 extra trace wins. On 7 fresh regressions tracing recovered 0 and reduction recovered 1. |
| Can a failed search supply a useful program? | In [955 groups where eleven searches missed](bench/LATTICE.md#results), combining outputs passed in 18 groups. The simpler two-program rule passed in 23. | Overlapping groups of archived function samples. Fifteen public fits failed further checks. |
| What if one test checks a whole record? | [Ten CPython modules](bench/RECORDS.md#results) gave 61/80 exact restorations with position differences, 16 with the verdict alone and 11 with final worker states. | Controlled faults and scripted workers. A custom checker tied at 61 and ran faster. Nine of the 19 misses were recoverable. |
| Can Mosaic find a repair when every check starts red? | [Joint experiments](bench/INTERACTIONS.md#reserved-results) restored 35 of 40 programs versus 24 without sharing requirements and 33 with randomized questions. | Controlled library mutations. Giving the true test map solved 36 with fewer trials. Four lacked a necessary edit. |
| Can checks be reused across different programs? | [Twelve-module trial](bench/ISOLATION.md#first-live-run-on-the-twelve-module-task) used 192 launches instead of 2,836 for the same patch. Import, recovery and audit took 233 seconds versus 2,855. | One controlled workload. Batching took 441 seconds and missed. Simple file copying also found the answer. |
| What if replaying every commit is too expensive? | [Budgeted recovery](bench/QUICK.md#results) matched the same 13 repairs in 24 histories with 1,216 non-base program evaluations versus 5,997. | Controlled faults on library functions. All methods missed 11 histories. Only one quick recovery at 24 trials. |
| Which edits turned a test green? | [Automatic experiments](bench/LOCATING.md#results) recovered 8 of 12 new pools at 48 proposals. Leaving out the split experiments recovered 4. | Generated faults on nine library functions. A supplied test map recovered 9. At the default 24 proposals automatic search recovered 3. |
| Can two failed submissions yield a passing patch? | [Django formsets](bench/REBASE.md) passed all 75 mapped tests twice. | One recovery in five predeclared cases. A simpler merge tied it. Seven excluded submissions already contained the file. |
| Do reverted edits matter? | [SymPy](bench/EXCERPTS.md) passed 9 of 9 tests twice using an earlier display. The final submission passed 8. | Retrieval. Only one of 95 screened jobs gained a file version. |
| Can new tests correct a bad choice? | On [Django 11292](bench/HOOKS.md), two apparent successes failed on a subclass. Moving a registration passed three upstream tests twice. | One donor sufficed. The proposal and historical fix broke an existing flag. |
| Does past experience help? | On [172 controlled failures](bench/EXPERIENCE.md), learned preferences recovered 101, ordinary search 90. | Counting repeated lines recovered 99 at lower cost. [Exact recurrence](bench/RECURRENCE.md) was rare in real jobs. |
| How often does search fail? | [Four further Django issues](bench/ALIGNMENT.md) yielded zero accepted solutions across 14 policies. | One case had invalid controls. The later 11292 experiment used a known failure. |

On [SymPy 20438](bench/PROMOTION.md#results) all three original
nominees failed independent tests. A [second experiment](bench/RELATIONS.md#results)
used those failures and a case-specific adapter. Its selected patch
passed all five upstream methods twice. On 682 further observations it
gave 631 correct answers, 51 unresolved and no wrong answers. A simpler
single-provider repair tied it.

These are separate experiments. They provide no ranking of current
models or harnesses. Reports distinguish execution time, recorded agent
prices and unknown costs.

[More case studies](docs/cases.md) · [Measurements and misses](bench/README.md) ·
[Algorithm](docs/algorithm.md) · [Research](docs/research.md) ·
[Reproduce a run](CONTINUE.md) · [Contribute](CONTRIBUTING.md) ·
[MIT license](LICENSE)
