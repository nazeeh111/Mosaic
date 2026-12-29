# How far can one execution travel?

## Protocol before completing the matrices

A hundred patches can reuse the same file. That does not mean a test
of that file always has the same outcome. An import failure in another
module can prevent the whole suite from running. We will measure both
the opportunity and the risk with the original programs and native
batch probes. No model is involved in making or testing combinations.

These are exposed development cases. We selected them after inspecting
[earlier controls](COHORT.md), the [transfer](TRANSFER.md), counts of
file versions, some individual and combined observations and known
successes. We already know that a joint change can help on the first
two tasks. We also know of import failures and a failed transfer on the
third. This is a new exhaustive comparison, with no claim of blind
generalization.

Use the 17 pinned source archives in `sources.json` and previously
accepted inputs in `production.jsonl` and `transfer.jsonl`. For each
editable path deduplicate file bytes, including the base. Use every
Cartesian combination. No reference edits, fragments from excluded
workers, new tokens, synthesized code or selected test changes may enter
the pool. Keep the full input count even when two versions are identical.

| Task | File versions | Whole programs | Local questions on each file |
| --- | ---: | ---: | --- |
| Django 14315 | 7 × 8 | 56 | Base client inheritance and override, PostgreSQL options and omission |
| SymPy 19783 | 6 × 7 | 42 | Dagger right unit, plain product and adjoint square, operator left unit |
| SymPy 14248 | 10 × 6 × 6 | 360 | String including sum, pretty and LaTeX with each product variant |

Run all **458** full batch probes after review in isolated copies of
the pinned sources. Check every original program against the earlier
measurements. Record load errors separately from other failures and
keep incomplete executions. Reuse a recorded full test only for the
same complete program under the same checker and inputs. Seal the
questions, sources, proposed comparisons and timing policy before
examining new joint results.

### Two different contracts

1. **Integrated** runs the original probe on all chosen files together.
   For a local prediction, put only the chosen file into the base,
   execute the probe and read its assigned answers. Combine those
   answers for the proposed files. Compare predictions with every
   actual integrated result. Record both kinds of errors and import
   failures. Stress the assumption by also assigning the right unit
   question to the operator. Prior data suggested this is unsafe.
   No predicted answer can certify a joint pass or prove a joint miss.
2. **Isolated plus integrated** explicitly requires each local check
   to pass in its base context, then all checks to pass together.
   Evaluate a local input only once. Failure in that context refutes
   every combination containing it under this stronger contract.
   Count exactly how many actual integrated successes that rule would
   exclude. Separately compare requiring each group to pass in
   isolation alone. These three definitions can yield different sets
   of winners. Never report the third as fixing the original issue.

The primary question is how much of the joint outcome is predictable
from the local measurements. For each task report the full confusion
table, individual disagreements and unsupported assumptions. Compare
all joint programs, all isolated projections followed by actual
verification of each surviving combination, and short-circuiting on
one local group at a time, including the best group order selected in
hindsight. Count all distinct invocations and charge their recorded
wall and CPU times from the common table. Also charge the original
base and input pool when simulating normal Mosaic recovery. Include
failures, acquisition, planning, reruns and separate validation costs.
Report the number of surviving answers available, the first working
answer in fixed base-first file order, and any misses. Compare against
earlier selection, whole and adaptive outcomes where implementations
and budgets differ. An exhaustive inventory is a different task from
finding one answer. Do not treat a ratio against complete enumeration
as a speedup over a competitive early-stopping search.

Use fresh copies and the independent upstream checks for new public
successes. Charge every distinct nominated program and confirm
successes a second time. Retain earlier excluded submissions, changed
answers, failed checks and limits. Directly repeated historical public
answers and the new measurements are a development resource. Original
agent latency and cost are unknown. Predictions of one agent are
potentially correlated with others.

### Precedents

[Build Systems à la Carte](https://www.microsoft.com/en-us/research/wp-content/uploads/2018/03/build-systems-5ab0f42d0f937.pdf)
separates the order of evaluation from the decision to rebuild.
[AccMut](https://arxiv.org/abs/1702.06689) shares execution for mutants
with equivalent states. [PatchFusion](https://arxiv.org/abs/2607.01597)
combines candidate edits without test feedback. These are precedents
for reusing work. The question here is when a failed multi-file
submission can donate a behavior to another and how much evidence
is needed to distinguish that from an interaction between files.
