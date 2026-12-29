# Can a printed excerpt recover a discarded implementation?

The agent can display a small region after an edit, change it again
and submit only the last diff. A display of eight lines is evidence
about those lines. It says nothing about the rest of the file.

## Design before testing the candidate

Screen the 56 [multilingual cases](multilingual.json) and the 39 local
September Python traces under `work/new`. Pin the exact list and raw
hashes. In a preliminary search we inspected successful tool types,
names and output sizes, looked for consecutive writes with no full diff
between them and read some examples. Of six adjacent Python writes
without intervening diff evidence in this initial count, one on SymPy
19495 stands out. Event 51 reports a successful replacement, event 53
prints lines 241 through 248, and event 61 reports another replacement.
No intermediate complete diff in the archive records that first change.
The run printed native test feedback. We saw the problem, base file,
intermediate edit, submitted edit and indications of test success and
failure. This is a selected development case. Count the assignment even
if the earlier implementation fails. Freeze the public probe before
examining the upstream solution, test changes or mapping for grading.

Use a successful, uniquely matched tool observation of a single literal
`sed -n 'N,Mp' path` command. Consume data only. Never run a command
found in a trace. Require a nontruncated display with every requested
line, only ordinary line endings and the declared file in scope. Require
the first two lines at the requested location in the pinned base and
the last two lines at a unique later location. Require both anchors
to identify unique spans. Bound display size and the gap spanned in
the old file. Preserve the base elsewhere. Reject unchanged or ambiguous
results. Test the alternative as a charged proposal. A matching projection
is not evidence that a whole program was observed, or that no worker
ever wrote these bytes. Keep the original input gate separate.

### SymPy 19495

* Base `25fbcce5b1a4c7e3956e6062930f4a44ce95a632`, archive SHA-256
  `c2d68e442c66575e132b943979cf9a80bfbefd06051c0ff7a4708763b96a69e3`.
  Change only `sympy/sets/conditionset.py`. Its SHA-256 is
  `3b942f9441e606df1024aca875272c7b751d8f3a318d11384b42bb1964b8ab43`.
  Use the [pinned 42-call trajectory](screen.json) in the
  [September Gemini archive](traces.py).
* Exercise substitution of a parameter distinct from the bound variable.
  Include the rational image-set case from the issue, rejection outside
  the interval, known-positive symbolic substitution into a restricted
  base, and substitution leaving the condition unsettled. Expect a true
  condition to return the substituted base set. A replacement symbol
  with positive assumptions is a deliberate test of the visible special
  case in the submitted diff. These are [public checks](fixtures/substitution.py).
* Compare the full CLI, with and without the displayed region, on the
  same complete inputs. Include every distinct proposal up to a budget
  of eight, seed 378, no reduction. Compare default, paired, additive,
  greedy, whole, repeated support, evolutionary and random search. Keep
  a zero-proposal selection control. Methods sharing programs may use
  the same recorded executions with charges attributed to each method.
  Check if deleting the whole changed conditional in the single submitted
  patch suffices. This is a deliberately simple, informed baseline.
* Lock the proposed programs before grading. Require base, submitted
  program and both fresh confirmations on the upstream regression tests.
  Keep broader regressions and differences between the historical task
  and a current native interpreter visible. No gate repair after seeing
  the outcome. Report all unknowns. A candidate already visible through
  an earlier display is a retrieval, even if no full input passes.
* Check the file reconstruction by independently applying the literal
  replacement as data and comparing the resulting text with both the
  recovered tree and the printed span. Never execute worker scripts.
  Report recorded generation charges, recovery and verification separately.
  The experiment uses no new model calls.

## Amendment before counting anchored matches

Keep the original, unmodified-output rule as the primary screen at
`dab8140`. Start with each trajectory's submitted modification paths.
A preliminary line-count check identified 218 matching display requests
on Python and 297 on the multilingual traces. Only one multilingual
output had the requested line count. Of the 290 with one extra line,
273 started with the same shell startup error about a missing file.
Run a supplementary screen using the existing Git diff importer's
corroboration rule. Remove exactly one such first line if it occurs
on at least two successful tool messages in that episode and removal
leaves exactly the requested lines. Require all the same independent
anchors. Do not remove other leading or trailing text. Report the
counts separately. SymPy 19495 has no such extra line.

Pin each displayed source needed for either screen before checking
whether a changed display occurs. Look at complete diffs and individual
file diffs for comparison. Call a projection additional only if the
observed file differs from the base and its complete and partial file
versions. A projection can be different because the unchanged file
prefix or suffix is an assumption. Check quoted displays and anchored
projections independently, including all reported additions. Neither
failed anchoring nor a command outside this limited syntax establishes
absence of an earlier edit.

## Result on the archived run

**The version recovered from eight printed lines passed all nine
mapped upstream tests twice.** The base and the final submission
each passed eight. Both failed `test_subs_CondSet`. The unmodified
archive reports the same failure on the submission. The recovered
version had already appeared inside this real Gemini 3.5 Flash run.
The gate records `excerpt_match: true` and `new_over_failed_pool: false`.

The submission handles an ordinary numerical substitution. It can still
confuse a replacement symbol with the variable bound by the set. A
substitution whose truth follows from the new symbol's assumptions
illustrates this difference. The earlier implementation removes the
special case and lets the usual constructor handle it. Applying the
first literal edit to the pinned source reproduced the entire proposed
file. Applying the next edit to those bytes reproduced the submission.
These comparisons used string operations on data, without running the
agent's shell or Python actions.

| Program | Public checks | Mapped tests after the PR | Same names before the PR |
| --- | ---: | ---: | ---: |
| Base | 2/4 | 8/9 | 9/9 |
| Submitted | 3/4 | 8/9 | 9/9 |
| Recovered | 4/4 | 9/9 twice | 8/9 |
| Upstream implementation | 4/4 | 9/9 | 8/9 |

The [upstream change](https://github.com/sympy/sympy/pull/19495)
revised an existing expectation and added the reported example. The
old test expected the empty set in one case where the revised test
expects an interval. Both the historical implementation and the recovered
program fail the old assertion. They differ in source text. The
[grade](results/excerpt-grade.json) retains both versions' results.

These are local executions on CPython 3.9.6 using the historical
SymPy source and mpmath 1.3.0. A [module loader](fixtures/load_version.py)
asserts the path of the actual candidate module. We called the nine
named functions from the [upstream test file](https://github.com/sympy/sympy/blob/ec61d9dbc8142121e3224b2c359a27925206ab1f/sympy/sets/tests/test_conditionset.py)
directly. A tenth function marked as an expected failure was outside
the archive mapping. No skipped test counts as a pass. The check is
scoped to this issue and uses neither a full SymPy suite nor an
official SWE-bench runner.

### How much did the display add?

[The public decisions](results/excerpt-public.json) were published at
`a577e01` before grading. Selection and all eight search methods missed
without excerpts. The complete diff provided a single edit, leaving
only the original program and the submitted tree. With the excerpt
there was one additional admissible program. Adaptive, paired, additive,
greedy, evolutionary and random search tried it first. Selection, whole
unions and repeated support still missed. Deleting the known changed
conditional in the terminal file produced the identical passing answer.
That informed baseline needs the location of the exception to remove.
There is no demonstrated advantage from the order of search here.

| Command path | Public test processes | Independent processes | Total CPU s | Total wall s |
| --- | ---: | ---: | ---: | ---: |
| Complete diffs, audit and reproduction | 5 | 0 | 24.48 | 529.51 |
| Excerpt, audit and certification | 5 | 4 | 44.34 | 1,026.60 |

Both rows include source preparation after download, initialization,
import and two confirmations. The first also pays for reproducing the
gap. The second includes 442.85 seconds for the certification command,
including two fresh evaluations of the proposed bytes. The command
itself for recovery took 389.34 and 542.55 seconds respectively.
The original 42 model calls span 329.02 seconds. Total original
generation time and price are unknown. The trajectory's zero price
field has no corroborating price entry. All search and checks used
zero new model calls. Host contention and importing the archived
package anew on each check contributed to high latency.

The shared positive controls cost an additional 226.25 elapsed and
9.31 CPU seconds. An initial negative calibration used 117.28 elapsed
and 4.52 CPU seconds. Checking the earlier expectations separately
used 389.93 elapsed and 17.45 CPU seconds. The other methods reuse
the measured query table. The [verifier](verify_excerpt.py) charges
each the actual checks it would require plus confirmations of its
answer or the closest witness. It reports their planning CPU separately.
The informed baseline pays the measured proposal time of the matching
program. These are replay costs. Only the two rows above ran through
the full CLI.

### Coverage across the archive

The [screen](results/excerpt-screen.json.gz) covers 95 selected episodes.
There were 218 matching line requests on the 39 Python traces. Two
anchored changes survived, on Django 16502 and SymPy 19495. Only the
latter was absent from that worker's other captured file versions.
On the 56 multilingual traces none of 297 displays produced an
anchored change under literal matching. Removing a corroborated
diagnostic on 273 observations exposed two changes, on Gin 3227 and
Jekyll 9141. Both appeared in captured diffs. No command from the
traces was executed. The screen took 2.13 CPU and 21.88 elapsed
seconds after acquiring inputs. A second reader using line indices
checked each candidate against the substring implementation.

### Reproduce

No downloads are needed to check the compact records.

```sh
python3 -B -m bench.excerpt_screen
python3 -B -m bench.verify_excerpt
```

For a fresh run use Python 3.11+ for the harness and supply an absolute
path to the historical interpreter for the checks. The [source pins](excerpt-inputs.json)
and the [driver](capture_excerpt.py) identify the required inputs.
Prepare in a fresh disposable environment. Inspect the pinned programs,
fixture and changes before running them. Retain the same tools and PATH
throughout. The recovery CLI used `dab8140` and the independent runner
used `80f63f3`. Use current source for a new measurement in its own folder.

```sh
python3 -B -m bench.excerpt_screen --sources work/displays
python3 -B -m bench.capture_excerpt prepare --python /usr/bin/python3
# Review the extracted source, archived changes and test dependencies.
python3 -B -m bench.capture_excerpt plain
python3 -B -m bench.capture_excerpt excerpt
python3 -B -m bench.excerpt_compare --pack work/conditions --file work/conditions/sealed.json
python3 -B -m bench.excerpt_grade prepare
# Review the upstream tests and positive control.
python3 -B -m bench.excerpt_grade grade
python3 -B -m bench.excerpt_grade previous
python3 -B -m bench.verify_excerpt --pack work/conditions \
  --public work/conditions/sealed.json --file work/conditions/graded.json
```
