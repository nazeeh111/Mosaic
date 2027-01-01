# Continuing Mosaic

Mosaic keeps the work from a failed coding job, tests proposed repairs
without a model, and leaves an executable task when recovery misses.
Use this guide to reproduce the measured behavior or pick up an experiment.

## Start from a clean checkout

Use Python 3.11+ and Git. For the optional adapter, install
`python3 -m pip install '.[pytest]'` in a virtual environment.
Run the following commands in the repository root.

```sh
python3 -B -m unittest discover -s tests -v
python3 -B examples/quickstart.py
python3 -B examples/handoff.py
python3 -B examples/by_call.py
python3 -B examples/from_one.py
python3 -B -m bench.verify_switch
python3 -B -m bench.verify_switch_cli
python3 -B -m bench.verify_mbpp
python3 -B -m bench.verify_offsets
python3 -B -m bench.verify_choice
python3 -B -m bench.verify_choice --limits
python3 -B -m bench.composition_scope
python3 -B -m bench.variance.verify
python3 -B -m bench.variance.budget
python3 -B -m bench.verify_lattice
python3 -B -m bench.verify_lattice_tail
python3 -B -m bench.verify_lattice_native
python3 -B -m bench.lattice_holdouts
python3 -B -m bench.lattice_holdouts --tail
python3 -B -m bench.choice.verify
python3 -B -m bench.choice.landscape
python3 -B -m bench.verify_records
python3 -B -m bench.record_misses
python3 -B -m bench.verify_interactions
python3 -B -m bench.trace_study
python3 -B -m bench.worktree_replay
python3 -B -m bench.selected_replay
python3 -B examples/lineage.py --keep lineage-trial
python3 -B -m bench.verify_experience --summary
python3 -B bench/check_guards.py
python3 -B -m bench.witness_examples
```

Use a new directory for each `--keep` run. The examples create their
own temporary Git projects. The evidence checks above use the
committed measurements offline. A [native reproduction](bench/README.md#reproduce)
also requires pinned external inputs, interpreters and sometimes
substantial build time. Follow [execution boundaries](SECURITY.md).
Inspect the code before running any submitted programs.

For a live project, read [the task guide](docs/usage.md) and
[worker integrations](docs/agents.md). Commit the tests and identify
editable paths before importing attempts. Preserve the ledger and its
`results` directory locally when resuming a job. Check `mosaic inspect`
and audit its last report before another search or worker launch.
A task ledger may contain private or discarded code. It does not belong
in a GitHub issue or a public repository.

With an installed checkout and a compatible Codex CLI, run
`python3 -B examples/quickstart.py --codex-mcp` to exercise the
[worker tools](docs/agents.md#give-a-worker-two-mcp-tools).
It makes no model turn and writes no user configuration.

## What is established

| Question | Evidence | Decision for the next experiment |
| --- | --- | --- |
| Can a contribution disappear between samples? | [Worker tests](tests/test_worker_commits.py) and [Requests 1142](bench/GUARDS.md) recover private Git commits after branch switches. [Gson](bench/CROSS_LANGUAGE.md) has a real abandoned fix. | Measure intermediate implementations separately from terminal selection. A replayed sequence is not the original command history. |
| Can two rejected solutions supply a third? | [Django precision](bench/OFFSETS.md#independent-gate-results) passed 8,192 fresh comparisons. A Boolean and two negative precisions failed, then a [new bound](bench/OFFSETS.md#wider-result-and-transfer-limits) passed the wider checks. | Preserve input types in the next contract. Report the two earlier programs as related, generated repairs. |
| Can two failed versions suggest a third? | [Requests](bench/GUARDS.md), [Django and SymPy](bench/PROPAGATION.md) include limits, negative controls, equal budgets and simpler interventions. | Keep Python propagation opt-in. A repair can pass a weak contract and still be wrong. |
| Can one unresolved task help the next? | [Controlled comparison](bench/EXPERIENCE.md) recovered 101 of 172 failed pools. Adaptive recovered 90. Prior line frequency recovered 99 at lower cost. [Archive coverage](bench/RECURRENCE.md) was sparse. | Keep memory local and optional. Test generalization without exact recurring lines. Charge learning time and report regressions. |
| What task is justified after a miss? | [Bounded diagnosis](docs/algorithm.md#the-smallest-justified-next-task), [example selection](bench/HANDOFF.md) and [selective tests](bench/CELLS.md). | Use `mosaic reproduce` for a fresh check. Separate an observed minimum from an enumerated one. A skipped test is unknown. |
| When is another agent worth running? | [Priced routing](bench/ROUTING.md) and [repeat decisions](bench/PORTFOLIO.md) use historical trials. | Keep agent spending explicit. Unknown prices stay unknown. Routing and code recovery answer different questions. |

At `6932e7e`, the local Python 3.13 run with the pytest adapter completed
218 tests. The wheel and source archive matched the checkout. Each
installed demo ran three times on Python 3.11, 3.13 and 3.14. The
[installation receipts](bench/results/installed-6932e7e.json) identify the
exact builds. These refer to one source revision. Rerun the commands
on a newer checkout before drawing conclusions about that version.

## Active research

* [Whole-file combinations](bench/FACTORS.md#measured-inventory) give a
  complete answer table on three real issues. Run `python3 -B -m
  bench.factor_recovery`. The 14248 witness misses four checks where
  three are possible. The 19783 proposal fails the broader test. Keep
  those baselines visible when changing the planner.
* [Scoped command reuse](bench/ISOLATION.md#reverse-order) saved 2,644
  process launches in each order on one controlled task. Verify both
  traces with `python3 -B -m bench.verify_isolation`.

* The [five Django decisions](bench/REBASE.md) and [later four-issue
  study](bench/ALIGNMENT.md) are closed. Keep their original proposals
  and denominators. [A rejected selection](bench/HOOKS.md) led to a
  new rule for an overridden method. One worker supplied all its code.
* [Unlabelled questions](bench/OBSERVATIONS.md) prompted a
  [representation experiment](bench/PROMOTION.md). Reproduce the
  public decisions and repeated grades with `python3 -B -m
  bench.verify_promotion`. Three different patches passed the public
  contract. All three failed the independent suite twice.
* The [second SymPy experiment](bench/RELATIONS.md#results) passed five
  upstream methods twice. The single-provider control tied the selected
  program. Keep the six losses relative to the historical implementation
  visible. Recount with `python3 -B -m bench.verify_relations`.
* [Python warnings](bench/STATIC.md) exposed unavailable observations,
  but also flagged executable attempts. Run `python3 -B -m
  bench.static_screen` to check the scheduling tradeoff.
* [Redis stream lag](bench/STREAM_LAG.md) reached the same union with six
  methods. It passed the first comparison twice but regressed on eight
  additional scenarios. Run `python3 -B -m bench.verify_stream` to check
  the evidence. The two-check conflict covers the eight recorded programs.
  Keep the registered extra panel sealed until any new candidate is frozen.
* [Cross-task ranking](bench/DISTANCE.md) improved early nominations
  with public distance hints. On 184 failed pools the default won
  after eight proposals, 113 to 111. Keep hints optional. A separate
  comparison of learned retention votes also lost to a direct rule.
  Verify the two panels with `python3 -B -m bench.verify_distance` and
  `python3 -B -m bench.verify_field`. For a miss, `mosaic reproduce
  "$R/next.json" --pair` can isolate a smaller difference between
  two measured programs. The receipt contains private code.

## Change and verification boundaries

The [evaluation contract](bench/PROTOCOL.md) distinguishes selection,
a new verified repair, an invalid test environment and an unsuccessful
search. Save negative measurements and pin the method before evaluation.
After a failed acceptance test, preserve its original result. If the
failure becomes a public check, use `mosaic extend` and retain fresh
checks for certification. Reuse a completed measurement only when its
identity and evidence match. If an interrupted worker might have
produced a side effect, inspect it before any retry.

Releases should be built from clean source, tested after installation
and identified by commit. Public evidence includes pins, reproducible
commands and reduced measurements. Raw third-party traces, machine
credentials, private ledgers, build workspaces and installed dependencies
are intentionally absent.
