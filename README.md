# Mosaic

**Recover a working Git patch from failed coding agents.**

Mosaic records edits as agents work, including revisions they later abandon.
It runs your checks against the base and each distinct snapshot, then tests
new combinations of edits. Recovery makes no model calls. If the search
stalls, the next agent gets a runnable example of what still fails and a
patch that preserves the most observed behavior.

Mosaic is an experimental, local harness for trusted projects. It writes
patches and evidence to a private task directory. Your checkout stays as it
was. Run untrusted code inside your own isolated environment.

[Continue development and reproduce the evidence](CONTINUE.md)

## Try it offline

With Git and Python 3.11 or later, run

```sh
git clone https://github.com/nazeeh111/Mosaic.git
cd Mosaic
python3 examples/quickstart.py
```

Two scripted workers try to fix negative offsets and counts in a pagination
function. Both accidentally change the return type. The demo uses the real
CLI, preserves the first failure, tests a combined repair and applies it in a
temporary Git repository. A separate check exercises 224 input pairs. Add
`--keep trial` to inspect the SQLite ledger, residual task, report and patch.

After a miss, run `mosaic reproduce "$R/next.json"` with `R` set to the
result directory printed by `recover`. It rechecks the witness and finds
[earlier programs that passed missing checks](docs/usage.md#5-handle-an-unsuccessful-search).
No agent starts. For a chosen check the receipt shows the gains and
losses of the closest example.

## A repair from two unsuccessful submissions

Django formsets lost the CSS class for errors that belong to a group of
forms. One program fixed how an empty error list was created. A second
fixed how a validation error replaced that list, but also changed
initialization. Mosaic combined the two relevant changes. The three
distinct eligible inputs passed 71, 71 and 73 of 75 upstream tests.
The combined patch passed all 75 twice.

This was one recovery in [five predeclared cases](bench/REBASE.md).
A simpler three-way method found the same answer. Seven successful
submissions excluded from the failure pool already contained the exact
file. In a [later development study](bench/PROJECTIONS.md), the CLI
also recovered two different Django repairs. Each used one proposal,
with no model calls. All three matched the historical implementations
on [22 additional observations](bench/fixtures/django_observe.py)
written separately. [Rebuild the patches from the public submissions](bench/PROJECTIONS.md#reproduce)
without importing Mosaic.

## Recover an edit that disappeared before the first poll

In a [Requests replay](bench/GUARDS.md), two scripted workers committed
real submitted patches and switched back to the starting branch. Neither
edit survived in the working files. Mosaic recovered both from the
workers' private Git histories. With `--propagate`, its first proposal
fixed HEAD requests while preserving empty POST and payload handling.
It matched 252 comparisons twice. One original submission had passed
the upstream test while failing 96 of those comparisons. A simpler
repair given the right location also passed. This is a development case.

## Learn across two failed jobs

Run `python3 examples/lineage.py`. In the first job, no agent can finish
the task. Mosaic saves which single-line changes improved the checks.
In the second job, three agents make changes on separate Git branches
and revert them. Mosaic recovers the abandoned work from the commits.
The demo gives search one proposal. Memory helps it combine all three
changes, and a separate check exercises 112 cases twice.

[Import your branches](docs/agents.md#recover-commits-that-an-agent-reverted)
or [use a private memory directory](docs/agents.md#learn-from-an-unresolved-run).
On 172 controlled failed pools, the memory-assisted search recovered
101 patches, the previous search 90 and a line-frequency baseline 99.
The baseline cost less. The faults recur on the same functions. In a [separate archive
screen](bench/RECURRENCE.md), only three of 444 eligible issues shared
a whole-line change with another issue in the same repository.
[See all costs, misses and regressions](bench/EXPERIENCE.md).

## When every attempt misses the same behavior

On Django 13406, none of seven distinct submitted patches passed all
the tests. Inside one failed Gemini run, two methods wrote to the same
attribute. One handled its case correctly. Mosaic used the tests to
identify which expression to copy into the other method.

The first proposal passed all 35 mapped Django tests twice. A separate
Python checker matched all 150 restored queries. The historical fix raised
an exception on 15 of them. That checker was written after seeing the
differences. This is a development case. The full local CLI run took about
20 minutes and the original model price is unknown.

[Reproduce the patch from the archived run](bench/ANALOGY.md#repeat-the-cli-recovery)
or [check the extra observations offline](bench/check_projection.py).

On [Django 16560](bench/EXPOSURE.md#reproduce-a-recovery-from-a-real-git-commit)
Mosaic retained eight fixes while undoing a regression. The first
proposal passed all 74 mapped tests and matched 600 further comparisons
twice. Both examples use `mosaic recover --coverage`. Coverage is optional
and costs extra test processes. Uninstrumented checks decide acceptance.

## When passing tests hide a bad repair

Eight different patches for Django 14140 missed the same two checks.
Mosaic's first repair passed all 205 mapped tests twice. Then a
database check showed it could turn a filter that selected two rows
into one that returned all four.

All eight patches touched the same conditional. Keeping its existing
default branch passed the 205 tests and two grids of 240 database
comparisons each, twice. A simpler static search also found this patch.
[Replay the submissions and compare the alternatives](bench/CHALLENGES.md#replay-the-twelve-submissions).
This follow-up used a known failure to design the additional checks.

## Combine work from three agents

Three failed archives from Gemini 3.5 Flash in mini-SWE-agent, Agentless
and MarsCode contribute to the same fix. The demonstration downloads
pinned public inputs into an ignored directory. The first command does
not run any submitted code.

```sh
python3 -B -m bench.relay
```

Inspect the three `donor-*.patch` files. Run the printed verification
command in a trusted, disposable environment. It imports separate peer
bundles, rebuilds the patch, checks every donor independently and tests
the output on 396 input combinations twice. This is a selected, known
case. See [the replay record](bench/results/relay.json) and
[execution boundaries](SECURITY.md).

## A real edit that an agent threw away

A Gemini 3.5 Flash session changed how Gson compares integers, then
replaced the working edit. Mosaic retained the earlier version. In two
fresh JVMs it passed all 26 tests in the upstream `JsonPrimitiveTest`
class with the regression patch applied. The final submission and the
unchanged base each failed the same test.

Read [the reproduction steps and the other three cases](bench/CROSS_LANGUAGE.md).
With a JDK on PATH and an isolated environment for reviewed code, run
`python3 -B -m bench.junit` to repeat all five executions locally. The original
run cost a reported $0.78. Recovery made no model calls.

## What has worked so far

On ten selected real issues, seven pools had no individual patch that
passed the independent checks. Mosaic reconstructed two passing patches,
both on development issues. It recovered no new solution on the other
eight. All methods also missed four further issues. A later Django
follow-up passed 120 upstream tests twice after a missing file-upload
case was added to the contract. In a separate controlled experiment,
keeping intermediate edits raised recoveries from 21 to 65 out of 116 failed pools.

A [SymPy printer experiment](bench/VISITORS.md#results-on-sympy-14248)
combined ideas from two failed patches. After two revisions, the
generated patch matched all 1,128 reference outputs twice. The task
informed the design and no other tested issue triggered this rule.
It remains outside the default search.

See [the measurements and misses](bench/README.md) for budgets, competing
strategies, later counterexamples and a replay of priced agent decisions
across 64 repositories.

## Use your repository

Install from source with `python3 -m pip install .` in a virtual environment.
The CLI has no runtime dependencies outside the standard library and Git.
From your target repository, start with a committed base and a failing
`unittest` suite.

```sh
mosaic discover --path src/pages.py --goal 'Handle negative page arguments' > task.json
mosaic init task.json
mosaic snapshot first --patch ../first.patch
mosaic snapshot second --worktree ../other-checkout
mosaic recover --budget 24
```

For pytest, install `python3 -m pip install '.[pytest]'` from the Mosaic
source directory and add `--runner pytest` to discovery. See the
[Boltons example](bench/PYTEST.md) for a reproducible two-fix exercise.

The final command prints the result directory. Inspect the patch and test it
before applying it. Use a [custom contract](docs/usage.md) for another language
or test runner. Use [agent integrations](docs/agents.md) to capture edits
during a run, import archived traces or give a budget to a team of agents.

| Result | What to open |
| --- | --- |
| A passing input or a reconstructed candidate | `solution.patch` and `report.json` |
| No passing candidate observed | `witness.patch` and `next.json` |
| An unstable result or broken base | The report and `mosaic inspect --evidence ID` |

## How the search works

An edit can help one check and break another. Mosaic compares successful
and unsuccessful trees for each check, including evidence that an edit
needs to be **absent**. It can reverse a smaller change inside a competing
rewrite, test its prediction, and revise the explanation after a failure.
An agreement between tests on separate trees never counts as a solution.

[Algorithm and guarantees](docs/algorithm.md) · [Research notes](docs/research.md) ·
[Experiments](bench/README.md) · [Execution boundaries](SECURITY.md) ·
[Contributing](CONTRIBUTING.md) · [MIT license](LICENSE)
