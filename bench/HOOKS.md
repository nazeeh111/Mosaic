# Transplanting a change that never runs

## An exposed failure

On [Django 11292](ALIGNMENT.md#upstream-verdicts), two workers independently
replaced the empty body of a customization hook with a call registering
a new argument. Both passed all eight public checks. Both failed on
a real command that overrides the hook. Every one of 14 search policies
chose the same false positive. The earlier experiment stands as measured.

We saw the historical regression and reference changes. This follow-up
tests whether the earlier failure can yield a general, executable rule.
It cannot be a fresh test of correctness or superiority.

## Procedure

Use the [public checks](fixtures/alignment.py) unchanged. In a new Git
repository corresponding to the pinned base, import the two applicable
submissions through the actual CLI. Require the same nomination.
Introduce one [additional check](fixtures/overriding.py) where the command
registers a custom format. Use `certify --refine-to` to make a new task
only if that check rejects both publicly successful programs. The
additional check is exposed from this point on.

Give the default search and version 5 of `--propagate` one additional
program each on the strengthened task. Retain any first passing program,
including a previous hit. Compare the new implementation on an independent
copy of the same child state to avoid benefiting from its rivals' search
history. Charge wall time, CPU and executions for every stage and every
unsuccessful trial. Keep the original model expense unknown.

Test a structural rule. If different versions replace an empty hook with
a similar operation but all miss a check, try placing the operation
before dispatch to that hook. Require a direct receiver, a matching
argument, another call of the same form in the caller and a shared literal
first argument across attempts. Prefer a conditional variant using
a declared instance attribute. Keep the original empty hook and require
a fresh execution. A caller may interact with application overrides in
unanticipated ways. Repeating a registration can create a conflict.

Also try moving each donor independently. Compare with the simplest
possible rule that moves the first donor without using evidence from the
other. Repeat a successful candidate against the three historical methods
and compare with the upstream implementation on the separately designed
[additional scenarios](fixtures/independent.py). Report discrepancies,
including regressions against the base that also affect the historical
implementation. Check all 30 submissions for byte and syntax matches on
the declared file. Candidate generation may use only the base, failed
attempts and exposed Boolean measurements. Withhold extra scenarios
from the search. No inference during recovery.

The additional driver was written by an agent with the original tasks
and unmodified source, isolated from the patch and results. Its original
SHA-256 is `e020d38241ceff58eaa7fb986c700b39de5c69c2caa824df6857c3eb31bad3dd`.
The author ran both base cases. We inspected the scenarios before
implementation. This is a separate test author, without a blind external
replication.

## Outcome on Django 11292

Both submissions passed all eight initial checks again. Both failed the
override check and Django's own regression. From the strengthened task,
Mosaic proposed moving the guarded registration before dispatch, then
confirmed the nine checks twice. It used both edits to identify a
location. **Only one worker supplied code.** Moving the first worker's
replacement alone to that location gives the exact same patch.
This example supports the operation, without establishing a benefit
from multiple workers or an improvement on unseen tasks.

| Program | Public | Override | Upstream | Exact matches to reference behavior |
| --- | ---: | ---: | ---: | ---: |
| Base | 5/8 | Fail | 2/3 | 3/9 |
| Each of the two submissions | 8/8 | Fail | 2/3 | 3/9 |
| Guarded move, identical to first donor baseline | 8/8 | Pass | 3/3 twice | 8/9 |
| Unconditional move from second donor | 8/8 | Pass | 3/3 twice | 6/9 |

The two moves and the historical implementation produced stable
observations on two independent checkouts. Exact agreement compares
the recorded outcomes, events and four selected option keys when present.
It does not establish correctness.
The checks used by the solver missed all three distinctions below.

* An application that already defined `--skip-checks` worked on the
  base. Both moves and the historical fix broke it by trying to
  register the flag twice. A user requiring compatibility should
  reject the proposed solution.
* On a command with automatic checks disabled, the historical fix
  rejected a programmatic `skip_checks=True` call. Both proposals
  retained the base's successful call.
* The unconditional move also interfered with an application-owned
  option and accepted a flag for a command that had disabled checks.

[Rebuilding from all 30 archives](rebuild_hooks.py) gave 25 changed
files, 24 of them parseable. Four did not apply and one did not change
the file. Neither move appeared byte for byte. The guarded move had
no matching syntax tree. The unconditional one matched a submission
marked successful. File scope and missing observations limit those
claims. They say nothing about all possible existing solutions.

### Work and failures

| Search from the same evidence | New programs | Child tests | Search wall seconds | Search child CPU seconds | Outcome |
| --- | ---: | ---: | ---: | ---: | --- |
| Default | 0 | 6 | 257.12 | 18.75 | Exhausted, override missing |
| Propagation 5 | 1 | 7 | 249.98 | 21.26 | Inconclusive, syntax error |
| Propagation 6 | 1 | 8 | 249.37 | 22.62 | Guarded move confirmed |

Shared setup, ingestion, selection and rejection took 598.20 seconds.
Including those stages and audit, the respective elapsed sums were
944.50, 856.55 and 855.07 seconds. The default also includes
81.48 seconds to reproduce the remaining check in two processes.
Total measured child CPU was 59.36, 55.51 and 56.85 seconds, excluding
unmeasured setup CPU. These are sums of stages on a loaded machine.
The searches ran at different loads. The elapsed differences are
unsuitable for ranking speed.

One earlier pilot cost another 315.20 elapsed and 25.46 child CPU
seconds including audit. Review found that later fallback combinations
could reinsert a second registration into the old method. After
excluding them and ambiguous calls we reran on a clean copy of the
same evidence. The patch was unchanged. Both runs are in the record.

The 17 additional comparisons cost 267.03 elapsed and 18.80 child CPU
seconds, plus 43.70 and 0.06 for two checkouts. They include running
the exposed checks directly on each single-donor move, 18.42 and 14.90
seconds respectively, without the CLI, search or confirmation costs.
We recorded 89.44 elapsed seconds for one full roster rebuild. Repeated
preparation and diagnostic work were not fully timed. Original generation
cost and latency are unknown. Recovery made no model calls.

### Reproduce

Check all [recorded observations](results/hook-moves.json.gz) offline
with `python3 -B -m bench.verify_hooks`. The verifier recalculates the
attribution, inherited results, process counts, per-scenario differences
and failed trials from the stripped records. It cannot authenticate
executions on a different computer. After the [alignment input
preparation](ALIGNMENT.md), `python3 -B -m bench.verify_hooks --rebuild
"$MOSAIC_BENCH_DATA"` additionally reapplies all 30 submissions and
reconstructs both moves without importing Mosaic. Use Python 3.14 for
the recorded syntax digests.

For live re-execution inspect the submitted code and run in an isolated
environment. Set `MOSAIC_BENCH_DATA` and `MOSAIC_BENCH_PYTHON` to the
same absolute paths in each checkout. Leave the original driver in
place since the stored check commands point to it. From the repository
root use a new private directory for `D`, with the following commands.

```sh
D=$(mktemp -d)
export D
mkdir "$D/old" "$D/new"
git archive c93b87c | tar xf - -C "$D/old"
git archive 03acbe1 | tar xf - -C "$D/new"
# Preserve the original grading driver, before the class-skip change.
git show df0187b:bench/partition_driver.py > "$D/new/bench/partition_driver.py"
for step in public ordinary previous
do
  (cd "$D/old" && python3 -B -m bench.hook_study "$step" --out "$D/run") || exit 1
done
(cd "$D/new" && python3 -B -m bench.hook_study current --out "$D/run")
(cd "$D/new" && python3 -B -m bench.hook_grade --out "$D/grade")
(cd "$D/new" && python3 -B -m bench.hook_grade --repeat --out "$D/grade")
python3 -B -m bench.verify_hooks --pack "$D/run" "$D/grade" --file "$D/new-run.json.gz"
```

The public procedure runs the corrected method once, excluding the
unreleased pilot. Equivalent measurements can have different timings,
paths, execution identifiers and log digests.
