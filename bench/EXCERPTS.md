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
