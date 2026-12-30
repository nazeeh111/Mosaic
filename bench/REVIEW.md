# Can a passing repair hide a different defect?

[Six earlier upstream defects](results/challenge/transfer/README.md)
supply this controlled integration test. Each pair contains an old
implementation, a historical fix, earlier tests that pass on both,
and a regression that distinguishes them. The data and results were
already known. This exercise checks a workflow, with no blind transfer
claim.

Form six local Git projects with three different modules each. Hide
one regression at a time. Use only the earlier tests for the hidden
module. Use the regression tests of one module from each other project.
For the visible modules choose the east edge, zero factor and duplicate
range examples, where an incorrect value fails an assertion. Uncaught
errors can interrupt normal pytest discovery. Keep all six hidden targets,
including the problems whose own regression exercises an exception.

Start each project with all three old implementations. Provide three
patches, each carrying exactly one upstream fix. A single submitted
patch cannot satisfy both visible regressions. Run
`mosaic rescue --runner pytest --budget 1`. Keep unsupported tasks and
misses in the denominator.

Compare the ordinary `challenge --pytest tests` with `--explore 1`
and the same test tracing, and with `--explore 1` without tracing.
Use the default limit of 128 inputs. No arm gets a function name.
All three methods make their choices before the separate historical
scorer sees the proposed behaviors. Count success only for the intended
entry point and defect family. For the traced exploration, simulate
the reviewer's answer with the known upstream fix after scoring.
Check that the emitted patch reproduces the expected program and
passes the strengthened suite twice. Run the later regression twice
on each first solution and on the simple union of all three files.

The modules come from real libraries. Grouping three problems in a
repository and giving a worker each upstream fix are experimental
choices. A direct union has every upstream fix by construction. The
question is whether the harness can expose the missing behavior,
ask for an answer and retain a checked patch. No participant in
this study is a live coding agent.

## Results

All six initial repairs combined two necessary changes and passed the
visible tests. Each failed the remaining historical regression twice.
The direct union passed that regression twice on every project.

| Question selection | Matches out of six | Calls observed | Wall / CPU seconds |
| --- | ---: | ---: | ---: |
| Current winner versus failing base, with traces | 0 | 3,096 | 215.96 / 20.34 |
| One extra program, without tracing | 3 | 2,576 | 167.13 / 16.10 |
| One extra program, with traces | 6 | 2,424 | 217.09 / 21.60 |

The passive comparison surfaced differences already covered by visible
fixes. Static exploration encountered ambiguous function selection, an
out-of-contract input and an inconclusive observation. With test tracing
the extra comparison identified a root tile, the eastern boundary,
empty entries, a zero factor, a duplicate range and a signed result.
In this setup the omitted module was the only untouched one. An extra
whole-file experiment therefore had especially favorable conditions.

For each matched question we simulated a reviewer's answer by selecting
the upstream implementation. The exported patch matched the union and
passed the strengthened task twice in all six cases. The union needed
no search to find the same bytes. These results measure finding a useful
question and acting on an externally supplied answer. They do not
measure whether a model knows the answer.

**Scoring correction.** The first scorer missed returned records and
dictionaries inside a result wrapper. A verification attempt caught
a second mismatch between the qualified and short names of a built-in
exception. The final run compared every eligible observation directly
with the [earlier standalone judge](results/challenge/transfer/judge.py).
All initial choices, versions, test counts and recorded question digests
matched the corrected run. The [record](results/review.json.gz) keeps
both complete runs. Use the corrected grades.

The corrected trials took 1,416.74 wall and 137.18 CPU seconds across
all stages, including setup, failures, all three selection methods and
independent testing. The first recovery commands used 362.27 / 35.06
and the six review replays 286.46 / 27.22. The original trial and the
interrupted scoring correction also cost 2,096.76 / 127.14 and
1,107.38 / 65.33 outer seconds. These two outer timings are author
reported. The trials used zero model calls. Host load varied and no
hardware price was available.

Run `python3 -B -m bench.verify_review` for an offline recount. To
repeat with Python 3.13 and pytest 9.1.1, first
[restore the reviewed slices](results/challenge/transfer/README.md#reproduce).
Inspect them before execution. Use two fresh directories.

```sh
python3 -I -B bench/results/challenge/transfer/transfer.py prepare work/review-input
python3 -B -m bench.review_study work/review-input work/review-output
python3 -B -m bench.verify_review --run work/review-output
```
