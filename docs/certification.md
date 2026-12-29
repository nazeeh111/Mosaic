# Resume an interrupted independent check

A normal [certification](usage.md#3-recover-and-inspect) runs
every check from scratch. For an expensive pool, give one certification a
name in the private task ledger. Use 1 to 64 ASCII letters, digits, dots,
dashes or underscores. Start with a letter or digit. Set `R` to the
solution directory printed by `recover`.

```sh
mosaic certify "$R/report.json" --gate acceptance.json --checkpoint release-1 > receipt.json
```

Read the committed progress at any time without running checks.

```sh
mosaic inspect --certification release-1
```

An `unfinished` record can mean the original process is still running.
Check that its commands stopped and inspect any external effects before
retrying. Use repeatable local tests. To continue that interrupted run,
keep the same working environment and use

```sh
mosaic certify "$R/report.json" --gate acceptance.json --resume release-1 > resumed.json
```

The base and every requested confirmation of the proposed solution run
again. Only completed checks of distinct original inputs can be reused.
An interrupted input starts over. Mosaic compares all previous observations,
including earlier base and winner results. A gate error or conflicting
verdict makes the result inconclusive. A completed run closes its name
even after rejection. Omit both options or choose a new name for a fresh run.

The checkpoint binds the state directory, validated report, input pool,
gate fingerprint, repeat count and optional `--refine-to` destination.
If a refinement already exists, inspect it before starting anything else.
Fingerprinting does not capture every external dependency. Change the
task's `epoch` when an untracked dependency changes and use a fresh run.

The receipt's `checkpoint` object lists reused input hashes, previous
observations that were repeated and interrupted evaluations. The
`completed_test_*` totals cover all recorded evaluations across the run.
`current_test_*` covers only those completed by the final invocation.
Seconds include checkout and check time. A reserved evaluation without
a committed result has unknown cost and is listed separately.

Named certifications share a local writer lock. Each result is committed
in SQLite and checked against the saved history before reuse. The final
receipt is saved when the name closes. If output was lost, use the same
`inspect` command. It checks the saved history and receipt digest and
returns `status` set to `recorded`. The original grade is in `receipt`.

Keep the ledger private. The checks detect accidental drift on a trusted
machine. They cannot protect against someone who can rewrite the ledger.

## What survived an interruption

In a separate replay of [More Itertools, seed 27815](../bench/DISTANCE.md#installed-results),
we copied the task ledger and interrupted the CLI after the base and
10 of 16 distinct worker inputs had finished. Resuming ran nine evaluations
instead of starting all 19 again. It rechecked the base, finished the
six remaining inputs and confirmed the solution twice. Every verdict
matched the original receipt, including eight upstream tests and 64
additional examples per evaluation. The solution still needed three
worker histories.

The first invocation used 573.85 seconds of wall time and 25.63 CPU
seconds. The second used 442.51 seconds and 19.85 CPU seconds. Across
both invocations, 20 evaluations completed and one stopped mid-check.
Its individual cost is unknown. The timing includes that interrupted
work and excludes the gap between invocations.
