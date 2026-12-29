# How much does starting Django for each edit cost?

## Protocol before measurement

Measure public feedback on a [known repair](FALLBACK.md). Keep the exact
programs, public checks and decision rule fixed. Earlier observations are
known. This tests the cost and accuracy of replay on reviewed edits, with
no claim about independent certification, unseen issues or the frequency
of recovery.

Use the [public record](results/fallback-public.json.gz) from
`6c65ca397762f259ce053c40e0f05716bec5b987`. Its SHA-256 is
`f00dc6054f8f18c9b5e23ffa79c6483f19e187af8942b789154f8926b4841fc1`.
Take the first occurrence of each tree across adaptive, single and agreement
in that order. The 24 hashes in order have Mosaic digest
`1380254dee68cbbd410ea49661256e1c2e39cac35af7983b847f5f000496de5d`.
They cover the base, ten distinct failed inputs from 21 submissions,
twelve unsuccessful adaptive proposals and one winner proposed by both
single-input deletion and agreement. Three proposals failed to compile.
The shared winner gives agreement no advantage over deletion.

1. **Fresh** uses the existing [probe](fallback_trial.py). Stage Django
   once per run, replace both files for each program and use one isolated
   Python process for all seven checks on each valid tree.
2. **Bytecode** uses the same probe and process boundaries. During the first
   valid observation, cache the imported, unedited Django modules in the
   disposable checkout. Charge cache construction. Neither editable file
   may have cached bytecode.
3. **Methods** starts Django once and tests the real forms in that process.
   Accept only the reviewed hashes. Require the same syntax outside the two
   `id_for_label` bodies, including unchanged signatures and decorators.
   Install the reviewed implementations for one observation and restore
   the original descriptors even after an exception. Count valid programs
   outside that restriction as misses and run them with Fresh. Stop on
   unreviewed input or setup failure.

Run Fresh, Bytecode and Methods in order, then Methods, Bytecode and Fresh in
reverse order of trees. Each of these six runs starts from an independent
checkout without a prior result cache. The OS file cache may be warm.
For every run require the exact seven public verdicts, ordered exception
names and syntax rejections from the earlier observations. Recompute the
three decisions with the new outcomes in their original policy order.
Check proposal sequences and choices. Apply the winning patch and run
two additional, unmodified Fresh probes in each run. Preserve costs,
misses and disagreement even when a comparison fails.

Report wall and CPU seconds including children, checkout, program testing,
decision replay, confirmations and cleanup. Report shared archive and
trace reconstruction separately, also including it once per strategy in
a standalone total. Compare the sum over both orders against the faster
accurate fresh-process alternative for each metric. Record launches and
results for both orders separately. This is a small paired measurement
under variable machine load. It cannot establish statistical significance.
Recovery makes zero model calls. The original agent costs are unknown.

## Measured result

Methods reduced wall time by **60%** and CPU time by **57%** against
Bytecode, the fastest accurate alternative. This includes archive setup
and four independent fresh-process winner checks per strategy. Results
cover both orders of one public panel. They exclude the separate,
unchanged [independent grade](FALLBACK.md#acceptance-protocol).

| Runner | Forward wall / CPU | Reverse wall / CPU | Both with setup, wall / CPU | Test processes |
| --- | ---: | ---: | ---: | ---: |
| Fresh | 258.94 / 19.92 | 243.18 / 19.97 | 545.71 / 42.77 | 46 |
| Bytecode | 189.11 / 14.55 | 199.33 / 14.35 | 432.04 / 31.79 | 46 |
| Methods | 64.86 / 5.53 | 64.15 / 5.24 | 172.60 / 13.66 | 6 |

All times are seconds. The two direction columns include checkout, probes,
decision replay, patch application, confirmations and cleanup. The combined
column adds 43.59 wall and 2.89 CPU seconds to each pair for shared setup.
The actual six-run experiment paid setup once and cost 1,063.52 wall and
82.47 CPU seconds including the intermediate records.

The 24 observations matched in all six runs, including three syntax
rejections, five errors on disabled IDs and four on ordinary fields.
Both replay orders reproduced all three policy decisions and all twelve
fresh confirmations passed. Methods needed zero fallbacks. Bytecode
cached 183 immutable modules per run. The public probes alone took
292.17 wall seconds with Bytecode and 35.91 with Methods across both
orders. Setup and other work still accounted for 136.69 seconds of the
Methods total. Absolute times varied under concurrent machine load.

## Reproduce

The [protocol](https://github.com/nazeeh111/Mosaic/commit/353ff6dfab98e60ddd111324d0094b91be6a7045)
was published before timing. From a checkout that includes the runner,
verify the [record](results/fallback-timing.json.gz) offline without
executing Django or submitted code.

```sh
python3 -B -m bench.fallback_timing --verify bench/results/fallback-timing.json.gz
```

To repeat the measurements, follow the [archive setup](FALLBACK.md#reproduce)
through the review step. Use a disposable environment without credentials.
Set `MOSAIC_BENCH_PYTHON` to the absolute path of Python 3.11. The measurement
used Python 3.14 for the driver. Use an unused private output directory.

```sh
python3 -B -m bench.fallback_timing --run work/labels-timing
python3 -B -m bench.fallback_timing --verify work/labels-timing/timing.json.gz
```

The [driver](fallback_timing.py) regenerates the panel from the reviewed
archives. It stores a record after each complete run. Each timing pair is
wall then CPU seconds. `probe_processes` excludes the two confirmations.
The verifier recomputes the standalone totals and checks every result
against the pinned public trace.

The [worker](fallback_timing_worker.py) accepts only the fixed panel in
either order for method replay. It swaps the code of a method or property
getter temporarily. It does not reload the surrounding module. The
reviewed bodies read widget data without mutating process state. More
general edits can change globals, imports or other objects that persist
after the original methods return. A reverse replay can detect some
leaks and cannot rule them all out. This worker is confined to the study.
It never handles user tasks, and the independent grade stays unchanged.
