# Turn a disagreement into a regression test

Two patches can pass the same checks and still behave differently.
Mosaic looks for a small example you can judge. After you choose the
intended behavior, it tests your choice against the other versions.
The search makes no model calls.

## Compare Git commits

From a trusted project with Mosaic installed, run

```sh
mosaic challenge --git HEAD~1 HEAD --review
```

If a project uses pytest, point to an earlier test that exercises
the feature. This often works better when the change lives in a helper.
Install Mosaic with `python3 -m pip install '.[pytest]'` from the Mosaic
checkout in your project's Python environment.

```sh
mosaic challenge --git HEAD~1 HEAD --pytest tests/test_prices.py --review
```

The two commits are fixed before search. Neither command uses uncommitted
changes. The pytest option runs the selected tests on **the first commit**
to learn inputs. It does not establish that the second commit passes them.
Run your normal suite independently. A path or a pytest node such as
`tests/test_prices.py::test_total` works. Repeat the option for more tests.

The review shows one call and the outcome for each version. For example,
a function might return `1` on one version and raise `ValueError` on
another for the input `"++1"`. First check whether the call is valid.
Choose the intended outcome by number, then confirm the destination.
Press Enter to skip. If both outputs are allowed, or neither is correct,
skip the choice.

For a Git comparison, the default destination is a new
`test_NAME_review.py` in the current project directory. The generated
`unittest` runs without Mosaic using your project dependencies. It must
pass on the selected side and fail with the expected assertion on the
other side. A separate positive control checks that the other version
can actually be imported and exercised. Existing files are never
overwritten. Review the new test before committing it.

## Look for a second passing repair

Suppose a repair fixed the only visible failure, but a rejected patch
also contains an uncertain boundary change. Try other combinations
of the recorded edits before deciding what to keep.

```sh
mosaic challenge --explore 4 --review
```

For a pytest project you can add `--pytest tests`. Exploration works
on an existing recovery report. Set a limit between 1 and 32 for the
additional candidate programs. Mosaic first tries complete, previously
observed changes to files untouched by the winner. It then tries adding,
dropping or replacing individual edits and following their dependencies.
It skips programs already in the report. A fresh public run must pass
for the new program to enter the comparison. At most six programs are
compared. If no second pass is available the usual comparison against
the base still applies.

Check `exploration` in the JSON output for the tested program IDs,
outcomes and changes relative to the winner. The line numbers are in
the base. A single edit can span several lines. This search cannot
establish that the selected behavior is correct or unique.

Choosing a behavior shared by one or more passing programs with
`--explore` and `--to` also saves `reviewed.patch` in the new task.
Mosaic takes the first passing program with your selected behavior,
reapplies its patch and tests it twice against the extended suite.
The source report stays intact. The new measurements retain their
own identities and the program never becomes a worker submission.
Inspect the patch before applying it. See [six historical examples](../bench/REVIEW.md#results).
A choice involving only a failing
base still needs a new repair. Replay repeats the exploration, so count
its cost too.

## Compare passing recoveries

```sh
mosaic challenge --review
```

Run this after `mosaic recover`. Mosaic rechecks the current winner
and up to five other fully measured passes from the same report. If
only one solution passed, the comparison uses the failing base and says
so. An intentional improvement can explain the whole difference.

After `mosaic combine` or `mosaic rescue --by-call`, pass the printed
report path explicitly. For example, run
`mosaic challenge "$R/report.json" --review`. Mosaic replays the assembly
and tests the generated patch. With `--explore`, it tries removing edits
from that patch. If no alternative passes, it compares with the base.

Choosing an answer creates a new child task with an additional check.
The terminal prints its recovery command. That task retains the earlier
negative evidence. Existing successes have to earn the new check.
The old report and its solution remain available. The child needs this
Mosaic installation for the check. Use `--test` on explicit replay
when you need a portable test.

## Choose an entry point or replay one input

```sh
mosaic challenge --git OLD NEW --call src/prices.py:parse --seed '["+1"]' --budget 64
mosaic challenge --git OLD NEW --call src/prices.py:parse --input '["++1"]' --json
```

Each seed is a JSON array of positional arguments. A single `--input`
disables exploration. Names are relative to the repository root.
Use `--text` for copyable commands or `--json` in a script. The JSON
`replay` array pins the comparison and the exact input. An approved
`choices[].id` can be appended with `--accept ID --test tests/test_price.py`
or, for an existing report, `--accept ID --to NEW_STATE`. Mosaic
re-observes the input before writing. A changed decision invalidates
the choice. Never automatically accept the first answer.

| Status | Meaning |
| --- | --- |
| `difference` | A repeatable distinction. Either behavior may still be wrong. |
| `no_difference` | No stable difference in the usable sample. This cannot establish equivalence. |
| `inconclusive` | No reliable comparison. Check the call, dependencies and timeouts. |

Exit zero covers the first two statuses. Exit two covers an inconclusive
result or an error. Setup failures can print a diagnostic to stderr
without a JSON result. The default ceiling is 128 distinct inputs per
version. The budget counts proposals, with repeats and independent
checks charged separately. `cost.calls` counts attempted observations,
including unsupported values. `cost.seconds` measures the invocation.

## What the search can observe

* The target is a shared, synchronous, module-level Python function.
  In simple cases the tracer can infer a public function that forwards
  a test's method argument to an object. The report marks these inferred
  inputs. The public function runs afresh on every version.
* Examples come from older literal calls or explicitly selected tests.
  Syntax, nearby values, repeated labels, input order and calendar
  boundaries guide mutations. These hints cannot enforce an API contract.
  Inputs are small JSON-compatible values. Custom objects, callbacks
  and required keyword-only arguments generally need a wrapper.
* The observer compares bounded return values and exception classes.
  It distinguishes primitive types, lists, tuples, named tuples and
  string-keyed dictionaries. It ignores exception messages, side
  effects, argument mutation and output dictionary order. It reruns
  batches in reverse and confirms selected differences in isolation.
  This does not rule out hidden state or nondeterminism.
* The optional tracer disables automatic third-party pytest plugin loading
  and uses an empty configuration with collection rooted in the checkout.
  Projects depending on custom pytest settings may need a focused test.
  A timeout or unsupported call carries no evidence of correctness.

Temporary checkouts **execute project code**. They are not a sandbox.
Use trusted revisions or your own [isolation](../SECURITY.md). Captured
values can appear in process arguments, reports, terminal logs and tests.
Do not use sensitive inputs. See the [measured results and misses](../bench/CHALLENGE.md).
