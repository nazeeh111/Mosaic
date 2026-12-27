# Working with coding agents

Mosaic runs a command you choose. It samples editable files, keeps terminal
state on nonzero exit or timeout, and stores the run outcome. Recovery is a
separate operation with no built-in model client.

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

A run retains up to 128 sampled or explicit checkpoints plus its terminal
state. Inspect `events`, `samples` and `skipped` in its outcome. Each run is
local and may also be captured in a separate ledger and imported.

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
