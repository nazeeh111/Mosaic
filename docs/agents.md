# Working with coding agents

Mosaic runs a command you choose. It samples editable files, keeps terminal
state on nonzero exit or timeout, and stores the run outcome. A worker can also ask for tests and a better patch before it exits.
Recovery has no built-in model client.

## Wrap a command

```sh
mosaic run --agent local-editor --timeout 600 --interval 0.2 trial-01 -- my-agent '{task}'
mosaic inspect
mosaic recover --budget 24
```

The flag position matters. Put run options before the run ID. Each command
argument equal to `{task}` receives a JSON object with the goal, paths,
checks, dependencies and any residual. The same object is available in
`MOSAIC_TASK`. The worker starts in a fresh Git repository with one local
commit. Name a new run explicitly after a failure. A duplicate ID cannot
start a second invocation.

Mosaic gives the worker a temporary HOME. Pass through only user-approved,
preconfigured environment variables with repeated `--inherit NAME` flags.
Never pass credentials to untrusted code. Avoid inline secrets in arguments.
The CLI records output digests and bounded accounting fields. It does not
archive a worker's private transcript.

For a trusted project and an explicitly configured Codex environment, the
following is an opt-in example that may incur model charges.

```sh
mosaic run --agent codex --meter codex --inherit CODEX_HOME change-01 -- \
  codex exec --ephemeral --sandbox workspace-write --json '{task}'
```

The meter reads reported token fields from completed turns. An incomplete
stream can omit usage. Fixed dollar cost can be supplied with `--usd` when
known. The [Codex non-interactive guide](https://developers.openai.com/codex/noninteractive/)
documents the flags and JSONL format. Mosaic's tests use deterministic
commands and replayed events. No paid provider run is required.

## Preserve an edit before it disappears

A 250 ms poll can miss a fast revert. Inside a worker, invoke

```sh
mosaic checkpoint before-refactor
```

This queues the bytes of the declared paths in the worker's own repository.
The parent imports the event into the ledger, including when the worker
has already exited. A tool hook can run the same command after an edit.
Use a hook that inherits `MOSAIC_ROOT` and `MOSAIC_TASK` and can invoke the
installed command. The host still enforces its own permissions.
[Codex hooks](https://learn.chatgpt.com/docs/hooks) and
[Claude Code hooks](https://code.claude.com/docs/en/hooks) describe the
PostToolUse event. Configure it only for the worker you intend to record.

A run retains up to 128 intermediate snapshots plus its terminal state.
Inspect `events`, `samples`, `git_history` and `skipped` in its outcome.
Each run is local and may also be captured in a separate ledger and imported.

## Ask for an experiment

Give a worker permission to test up to two different edits during the run.
For a team plan, set `"feedback": 2` on the relevant agent. Leave it at
zero for independent attempts.

```sh
mosaic run --feedback 2 --timeout 900 first -- my-agent '{task}'
```

Inside the worker, ask about the current checkout before rewriting it.
Use real names from `MOSAIC_TASK`. Predictions are optional.

```sh
mosaic probe pagination --expect '{"empty":true,"negative":true}'
```

Read `current` for gained, lost and missing checks. `prediction` separates
contradicted expectations from unanswered questions. `contrasts` gives
up to four observed pairs of programs one edit apart, with up to twelve
gains and losses each. The effect belongs to that pair. A different
combination may reverse it.

If `best` preserves every current pass and adds at least one, Mosaic can
supply a `patch.path` relative to the worker root. It checks the suggested
bytes against the exact probed files and confirms the candidate twice.
Read `best.missing` before calling it a solution. Review the patch and use
`git apply --check <path>` in the same checkout. Mosaic never applies it.
A changed checkout or a patch over 256,000 bytes suppresses the offer.
The worker's temporary checkout disappears when it exits. Reports and
snapshots remain in the supervisor's ledger. To verify all inputs and
reuse a discovered solution after a failed worker, run

```sh
mosaic recover --reuse --budget 0
```

When resuming a task with `progress.focus`, a live `mosaic probe`
also scores the [smaller objective](usage.md#test-the-next-small-change).
The reply's `focus` refers to the worker's starting task. `progress` can
describe a new handoff derived from this experiment. A worker can meet
the original objective and still have a failing test. Position gains
alone never authorize a patch suggestion.

With the built-in Python runners, `mosaic run --feedback 2 --coverage`
also allows up to four instrumented checks of the suite per fresh probe.
For a team, combine `"coverage": true` on the plan with a feedback budget
on the agent. A short-circuiting test may enter a new function and still
fail. `new_regions` lists up to four of these observations with the
check, program digest, source path and a representative edit line in
the **base**. These locations suggest what to inspect. They do not prove
an edit caused a change. The optional profiles count toward worker test
processes and time. A repeated probe of the same tree reuses the result.

For a single failing check, `progress` can identify the next region
visited by a failed trial. If every check still has the same verdict,
the next worker can resume from that trial after rechecking it.
The live client receives a patch only for a strict gain in passing
checks.

The supervisor takes a checkpoint and tests editable files over the
pinned commit in a separate checkout. It runs only the configured checks.
Each fresh request allows a base measurement, the current snapshot,
up to four new candidates and two confirmations. A measurement can run
many commands. The supervisor may also reuse earlier evidence and assemble
edits from ungraded history. The initial panel can include up to 31
previously graded snapshots. Check `unmeasured_history` before attributing
novelty. A duplicate tree in one run receives the earlier result, even if
the prediction or label changes. The per-run allowance is 0–16 distinct
trees, subject also to checkpoint limits. A missing response is
inconclusive. Inspect the ledger before retrying.

Tests run serially alongside the worker. A timeout stops the worker and
cancels queued experiments. An in-flight experiment can finish afterwards,
subject to the task's own command timeouts. Worker wait time overlaps
test time. In a subsequent report, `worker_test_processes` and
`worker_test_wall_seconds` summarize completed runs separately from the
current search. `worker_test_cost_complete: false` means some work lacked
a reliable receipt. Model usage and money still depend on the configured
meter and prices. Independent repeat plans reject live feedback.

### Give a worker two MCP tools

If the coding client can start a local Model Context Protocol server,
point it at the installed `mosaic worker-mcp` command. Start that client
inside `mosaic run` or `mosaic drive`. For example, add this to a
**worker-specific** Codex configuration, using the absolute path to your
installation.

```toml
[mcp_servers.mosaic]
command = "/path/to/venv/bin/mosaic"
args = ["worker-mcp"]
env_vars = ["MOSAIC_ROOT", "MOSAIC_TASK"]
```

* `mosaic_task({})` returns the goal, editable paths, check names and
  dependencies. A resumed worker also sees what to fix and preserve,
  the conflicting checks and the scope of the diagnosis.
* `mosaic_checkpoint({"label":"before undo"})` queues the current files.
  It takes no file paths or commands. A successful reply includes the
  label and a digest. Check the parent's `events` and `skipped` counts
  to confirm delivery. Each server can queue up to 128 events. The
  parent applies the combined run limit described above.

With `--feedback` the server also offers
`mosaic_probe({"label":"before undo","expect":{"empty":true}})`.
It uses the same supervisor and allowance as `mosaic probe`. Very large
tool responses carry counts and `abridged: true`. The local reports
retain individual measurements. For a scripted end-to-end test, run
`python3 -B examples/quickstart.py --codex-mcp --live`.

The server uses standard input and output. It reads neither the task
ledger nor private test commands. The task text and labels can still
be sensitive. A configured client may send tool results to a provider.
Use a trusted worker in an isolated environment. This tool interface
does not restrict what the worker itself can read or run.

To test both tools without a model turn, install Mosaic from this
checkout and put `codex` and `mosaic` on PATH. Run from the Mosaic root.

```sh
python3 -B examples/quickstart.py --codex-mcp --keep checkpoint-demo
```

The [scripted worker](../examples/codex_mcp.py) uses a disposable Codex
home and a disabled local model endpoint. It calls the
[Codex app server](https://learn.chatgpt.com/docs/app-server) directly.
The example uses its experimental `mcpServer/tool/call` API, tested with
Codex CLI 0.180.0-alpha.5.1. Two separate workers change different
lines, checkpoint, undo the edit and exit with failure. Neither commits.
The polling interval exceeds the timeout, so only the checkpoints can
supply the repair. The first search misses the negative count case.
The second uses both edits, removes a shared regression and passes
224 pairs twice. Inspect `checkpoint-demo/certificate.json` for the
independent checks and the smallest set of contributing workers.

For a client using the official TypeScript SDK, try the
[two-worker handoff](sdk-example.md). The second client starts from
the verified witness, reads the remaining check and saves another
revision before reverting both files.

### Staged changes and file saves

On exit, a wrapped worker can donate a staged version even if the last
file on disk differs. Only the task's editable paths are eligible.
Look for the digest in `git_history.index`. A missing field means no
additional staged version was recorded. `limit` and `unavailable`
indicate a full capture budget or an unreadable index. Outside a
wrapped worker, [read existing worktrees](usage.md#recover-uncommitted-work).

Some writers briefly truncate a file and fill it in a second operation.
When the only observed change is blanking existing files, Mosaic waits
for a second matching poll before saving the intermediate version.
`deferred_empty_polls` counts those waits. Explicit checkpoints and
terminal snapshots preserve empty files immediately. A sustained
incomplete edit can still break a check and stop a team with an
inconclusive result. Prefer atomic file replacement when possible.

### Commits between samples

A worker can commit an edit and switch away before the next poll.
After the command ends, `run` and `drive` read the recent [HEAD reflog](https://git-scm.com/docs/git-reflog)
of the worker's temporary Git repository. A new version that only
appeared in that history gets a `git-<commit>` label. The original
working repository's reflog is never scanned. Recovery tests those
versions with the original tests even if the worker committed new tests.

The collector reads up to 129 recent entries, including branch switches.
It follows first-parent links back to the worker's starting commit.
Unrelated roots and unreadable versions are skipped. Previously captured
bytes and the terminal snapshot do not consume another slot. History
gets the remaining intermediate slots and up to 128 MB of source.
Check `git_history.captured`, `skipped`, `truncated`, `unavailable` and
`seconds`. This time is separate from the original agent process.
An incomplete reflog can miss an edit. An uncommitted edit that
disappears between polls still needs an explicit checkpoint.

## Show a resumed worker how a missing check once passed

A failed run can contain a good example of one behavior. Start with the
current `next.json`. Set `R` to its result directory. Preview the examples
locally, then decide whether the worker may see this code.

```sh
mosaic reproduce "$R/next.json" --example-bytes 4096
mosaic run --from-next "$R/next.json" --example-bytes 4096 follow-up -- my-agent '{task}'
```

**The preview contains private source.** The default budget is zero.
A positive limit lets the named worker read these diffs. Its client may
forward code to a model provider. For `mosaic drive`, grant the budget to
an individual agent with `"example_bytes": 4096`. Independent repeat plans
start clean and cannot receive examples.

The preview and the run each recheck the starting program and every
selected example. A changed result blocks launch. The budget covers
UTF-8 patch bytes. It excludes metadata, model tokens and test cost.
Check `demonstrations.test_processes` and `test_wall_seconds` in the run
receipt for this additional replay work.

Inside the worker, `resume.demonstrations` in `MOSAIC_TASK` or the
`mosaic_task` MCP reply points to `.git/mosaic-examples/manifest.json`.
It includes the manifest digest, patch count and byte total. Each entry
in the manifest lists a worker-relative patch path, gains, losses and
the digest of the measured tree. Read these files before changing code.
Every patch starts at the **same initial witness**. Applying one can
break checks a different example passes. Never stack the patches blindly.
Mosaic keeps these files outside the Git worktree so `git add .` skips
them. Before launch it applies each patch in a separate copy of the
worker repository and compares the resulting bytes. A change caused by
project Git attributes blocks launch. The worker starts at the witness.

The selection uses only fully checked, eligible programs in this report.
It maximizes the number of distinct missing checks demonstrated within
the limit. Ties favor fewer bytes, then fewer lost checks summed over
the examples, fewer patches and sorted tree IDs. `optimal` is true only
when the bounded search proves that choice. Unmeasured results cannot
supply an example. An empty selection still leaves the worker a runnable
witness. See the [selection study](../bench/EXAMPLE_PATCHES.md).

## Recover commits that an agent reverted

Start a task at the shared base commit. The task file identifies the
editable paths and trusted checks. Name a separate run for each branch.

```sh
mosaic init task.json --base main
mosaic ingest red --branch agent-red
mosaic ingest blue --branch agent-blue
mosaic recover --budget 12
```

`ingest --branch` reads each first-parent commit after the base, including
a revert. Branches can be local names or locally available Git references.
It does not fetch, merge or check out the branch. The base must be on that
first-parent path within 128 commits. The total across distinct snapshots
is limited to 128 MB. Only the task's editable files become candidate
inputs. Test and support files stay at the base version. A final commit
can be identical to the starting tree.

## Learn from an unresolved run

When the same lines change repeatedly across versions, opt into a
private directory shared between tasks for the same project. Keep the
directory outside the editable paths. Use the same path when starting a
later task in a different state directory.

```sh
mosaic --state .mosaic/one recover --memory .mosaic/preferences --budget 8
mosaic --state .mosaic/two recover --memory .mosaic/preferences --budget 8
```

Both tasks must already have a pinned base and imported snapshots.
The first can end with an ordinary budget miss. Mosaic looks for pairs
of measured programs that differ by one unambiguous single-line edit.
A side wins a vote when it gains a check and loses none. Opposite votes
on that task cancel. Duplicate or ambiguous lines do not teach a preference.

For the next task, a vote counts only for the same path and pair of
line contents, in either direction. A local counterexample can veto it.
The adaptive search can use up to eight guided proposals, with at most
half the proposal budget rounded up. It still runs the current checks.
Reports retain the exact records needed to replay the decision.

The directory stores digests, directions and evidence indices. These
can reveal that a guessed line occurred. Keep them private. The first
accepted record for a source is kept. The store holds at most 4,096
records and four million bytes. There is no automatic eviction. A
current, audited miss with a stable witness can contribute. A known
solution under the same test environment or contradictory measurements
block learning. A task cannot train on its own base.

For manual control, `mosaic distill path/to/report.json` writes a single
JSON record from an eligible miss. Collect distinct records in a JSON
Lines file and use `--experience file.jsonl` on another task. Choose
either `--experience` or `--memory` for `recover` or `drive`. The file is
read-only. Neither mechanism starts a worker or transfers executable code.

Run `python3 examples/lineage.py` from the Mosaic checkout to see the
branch and memory workflows together. The [controlled comparison](../bench/EXPERIENCE.md)
shows a small advantage over simple line frequency, with some regressions.

## Import existing archives

```sh
mosaic ingest red saved.traj.json
mosaic ingest blue all_preds.jsonl --instance django__django-14315
```

Use the matching pinned Git base and scope. The mini-SWE-agent importer
accepts a terminal submission and successful tool results keyed to a plain
`git diff` action. An explicit path list must cover the editable set.
Git history, compound commands, pipes and partial path selectors are
ignored. Some shells print a missing-file warning from a startup script.
If that exact first line recurs in successful tool outputs and immediately
precedes a Git diff, the importer removes the warning and reports the
affected event labels. The file digest still covers the raw archive.
No shell command from the archive is executed. Diffs must apply to
the base within the editable paths. Inspect rejection counts. A matching
prediction must be unique and nonempty. Both line-delimited JSON and
single arrays are accepted, regardless of filename.

The report records the sum of directly measured worker durations under
`recorded_agent_seconds`. The complete sum `agent_elapsed_seconds` stays
null if any run is untimed. These totals may count overlapping work.
`observed_trace_span_seconds` adds only the spans visible in archived
timestamps. They can omit setup and completion. A zero in a provider's
historical cost field does not establish free usage. The total stays
unknown until every source has a price.

### Recover files that appeared only in partial diffs

An agent may run `git diff -- parser.py` before rewriting the parser,
then submit a change to both the parser and the renderer. Add
`--fragments` when ingesting the trajectory to retain the earlier
parser as a possible source of edits.

```sh
mosaic ingest red saved.traj.json --fragments
mosaic inspect
mosaic recover --budget 8
```

The importer requires an unambiguous successful tool call with a literal
subset of the editable paths. Git must apply the patch to the pinned
source. The old and new Git file identifiers must match the observed
bytes. It examines at most 128 nonempty partial diffs per trace and
allows up to 128 MB of reconstructed file contents. Check `fragments`,
`rejected` and `truncated_fragments` in the import result. The
`accepted` count still refers only to complete observations.

For a file patch from another workflow, use
`mosaic snapshot blue --patch ../parser.patch --fragment`. This form
also accepts a plain unified diff. Only the changed files are considered
observed. Review them with `mosaic inspect --tree ID`. When sharing
with peers, these observations require a version 2 source bundle. Bundles
with complete snapshots alone continue to use version 1.

Mosaic will charge the first test of a candidate assembled from a
fragment against the search budget. The [algorithm](algorithm.md#partial-file-observations)
explains how it chooses the other files. The `new_over_failed_pool`
claim covers only the observed complete inputs. It stays false when
there were none. The recorded files cannot rule out an unseen earlier
solution elsewhere in the worker's checkout.

### Recover an edit shown in a line range

A mini-SWE-agent worker can display a region with a command like
`sed -n '241,248p' sympy/sets/conditionset.py` and later discard that edit.

```sh
mosaic ingest earlier saved.traj.json --excerpts
mosaic inspect
mosaic recover --budget 8
```

Use `--fragments` as well to retain partial file diffs. Review the
materialized proposal with `mosaic inspect --tree ID`. The original
display contains only the range. Mosaic assumes the rest of the file
still matches the pinned base. The first and last two displayed lines
must identify unique, ordered locations, and the first pair must be
at the requested line. The importer accepts a single literal range of
4 to 256 lines with a final newline. It rejects ambiguous, incomplete,
unchanged and oversized projections. A repeated startup warning is
removed only if the remaining line count is exact. No archived command
runs. Check `excerpts`, `skipped_excerpts` and `shell_diagnostic_removed`.

The first 128 matching displays are eligible. Each is limited to 64 KiB
and their reconstructed files together to 128 MB. A version 3 bundle
carries the original range and observation separately from complete
programs. A proposal costs a search attempt, even in a one-file task.
If the output equals the direct projection, the receipt records
`excerpt_match: true` and withholds novelty credit. See the
[SymPy recovery and limitations](../bench/EXCERPTS.md).

## Drive a bounded team

The following plan is a template. Replace the executables with reviewed
local commands and enter the reservation limits you authorize.

```json
{
  "reserve_usd": 1,
  "search_budget": 20,
  "agents": [
    {"name":"reader", "argv":["agent-a","{task}"], "limit":1,
     "timeout":300, "reserve_usd":0.25, "checks":["empty"]},
    {"name":"writer", "argv":["agent-b","{task}"], "limit":1,
     "timeout":300, "reserve_usd":0.75, "checks":["roundtrip"]}
  ]
}
```

`mosaic drive plan.json` attempts deterministic recovery first and again
after each authorized worker. It prefers untried agents that cover remaining
checks. It stops on a passing result, an inconclusive check, or no eligible
worker. It reuses reservations and run IDs for the same plan. If a run
was interrupted, inspect the ledger and external effects before proceeding.
Changing a plan changes its identity.

A timeout still preserves the last readable snapshot. By default the
harness attempts recovery and stops before launching another worker.
Check `inspect_timeout` in the final history entry and review any external
effects. Invoking the same plan again keeps that stop in force. If another
attempt is safe even after a timeout, you can specify
`"on_timeout": "continue"` in the original plan. All attempt and
reservation limits still apply. Editing a plan creates a new budget
and tracking identity.

**Reservations are scheduling limits.** They do not limit a provider's
actual bill. Use provider-side controls for hard limits. If a worker has a
known fixed cost, set `usd` separately. Unknown costs remain unknown.

## Learn from completed tasks

Mosaic keeps two kinds of feedback separate.

* `mosaic learn a.json b.json > policy.json` learns an ordering for search
  strategies from successful new-solution receipts produced by `certify`.
  Run `mosaic recover --policy policy.json` on a different task. Each task
  contributes at most one vote per context and strategy. Only measured
  proposals can receive a vote. Inspect the counts and compare against the
  default before adopting it. A policy can preserve the default order.
* `mosaic history --gate acceptance.json --family parser >> history.jsonl`
  independently grades the first priced terminal attempt for each agent.
  This includes failures even if the task was never solved. Use stable agent
  names and comparable gates. Each record contains task identity, family,
  gate identity, costs and verdicts. It contains no prompts or commands.

To preview the next choice, save the following as `request.json`.

```json
{
  "agents": ["reader", "writer", "general"],
  "failed": {"reader": 0.18},
  "family": "parser",
  "horizon": 2,
  "loss_usd": 2
}
```

`mosaic route request.json --history history.jsonl` runs no agents. It
compares expected expense and failure loss for all allowed continuations
up to three steps, including stopping. Omit the family for a global
estimate. Use `null` for an unpriced failure to condition on its outcome
alone. A forecast requires comparable observations for all candidate arms.

For live scheduling, pass `--history history.jsonl` to `drive` and optionally
add `"routing":{"attempts":3,"loss_usd":2,"first":"reader"}` to the plan.
The scheduler uses each agent at most once in this mode. It can reweight by
repository or family with `family` and by observed spend with
`adapt_spend: true`. Both are optional. Only the plan can authorize worker
commands. The history supplies data.

The loss parameter states the value assigned to an unresolved issue.
Forecasts assume recorded outcomes transfer to new tasks. An agent
starting from someone else's partial patch can behave differently. See
the [routing replay](../bench/ROUTING.md) for evaluation limits.

## Decide between retry, switch and stop

For fully independent attempts, save the measured duration of each
priced run on the pinned base. The gate must reject the base and have
different commands from the search. Repeated agents need stable names.
Use one line per completed task.

```sh
mosaic history --repeats --gate acceptance.json --family parser >> repetitions.jsonl
```

This mode excludes warm starts and unpriced attempts. Preview a policy
with `mosaic route request.json --history repetitions.jsonl` and a request
such as

```json
{
  "strategy":"fixed", "agents":["reader","writer"],
  "loss_usd":10, "second_usd":0.002,
  "limits":{"reader":2,"writer":1},
  "reserves":{"reader":0.25,"writer":0.75}, "remaining":1
}
```

To apply it, add `"routing":{"strategy":"fixed","loss_usd":10,"second_usd":0.002}`
to a bounded drive plan like the one above. Supply `--history repetitions.jsonl`
and set each allowed repeat's `limit` to 2. Each worker starts from the
original commit. The recovery engine can reuse all workers' contributions
between attempts. A first success stops the plan.

The policy enumerates one or two attempts, including switching agents and
stopping without spending. To price a repeat, each common training task
must have at least two observations of that agent. An attempt is removed
from its own retry pool. `second_usd` expresses how much a second of waiting
costs you. Setting it to zero optimizes for price and unresolved tasks alone.

The optional `duration` strategy can change the second choice depending
on the elapsed first attempt. Its costs and benefits varied in
[the December data](../bench/PORTFOLIO.md). Time and loss preferences
do not change authorization limits. Keep inference access and provider
budget enforcement outside Mosaic.
