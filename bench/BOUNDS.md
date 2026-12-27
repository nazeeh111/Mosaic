# How far can static patch composition go?

Diagnostic on the ten previously studied [historic issues](COHORT.md).
The original outcomes and the sizes of recurring edit vocabularies are
known. Freeze these comparisons before grading the new combinations.
Use every original eligible submission, with the same source and gate
pins. Give the competitors an oracle that can choose **any** passing
candidate from their finite sets. They can skip the public checks.

* **Three-way merge.** Try every unordered pair of distinct submitted
  trees with the common base. Accept a file straight away if only one
  side changed it or both sides agree. Otherwise run
  [Git merge-file](https://git-scm.com/docs/git-merge-file) in both
  orientations. Keep all clean results and reject a pair in an orientation
  if any file conflicts. Do not synthesize a conflict resolution.
* **Repeated edits.** Count support across distinct submitted patch
  byte strings. Give one vote to each original edit in each patch.
  An edit needs two votes. Try *every* nonoverlapping subset across
  the whole repository, with no file, scope, parse, compactness or
  representative filters. Run separately for whole-line replacements
  and for the production token / line decomposition. Take their union.
  This is an upper bound for those specific choices of atoms and
  support. [PatchFusion](https://arxiv.org/html/2607.01597v1) motivated
  the question. Its parser and canonicalization can differ. No
  implementation-level comparison with that system is claimed.

Measure every new tree on the same upstream gate. Reuse the published
input and base verdicts, cross-checking content and pool identity.
Also rerun the unchanged base and the upstream fix. Repeat successes in
fresh checkouts. Retain build errors, conflicts, rejections, zero-candidate
cases and indeterminate results. A timeout or harness error prevents
a negative bound. Given a finite set and a functioning deterministic gate,
a zero means that even a selector with the gate answers cannot solve that
case within the set. A different decomposition, test or class of programs
can change the result.

Count new accepted trees over completely failed pools separately from
issues with a passing individual. Report all additional measurements and
CPU / wall times. An oracle uses privileged information and has a
different cost structure from budgeted online search. It cannot serve
as a deployable selector.
