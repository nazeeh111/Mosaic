# When several files change before one test turns green

## Experiment before the fresh trials

An ordinary history often links a file to a test through a single-file
change. A new passing check after a combined experiment can be hard to
attribute. More workers can increase the number of plausible causes.
The [first comparison](SEPARATION.md#results) missed all 24 cases
with two faults per file at four proposals.

For each check with at least one pass and one failure, consider every
editable file. A file remains a possible explanation if no two
observations with the same edits on that file disagree. With one file
left, retain a working version for the next proposal. With several
possible files left, put previously passing versions of one half
together with previously failing versions of the other half. Fit
this split around already useful choices, and use unrelated files
for other experiments in the same program.

If one file alone determines this check and both groups are represented,
either outcome rules out a group. An exact balanced split needs at most
the ceiling of log base two of the number of choices, if each query
is valid and a balanced split stays available. Two possible files
need one query and eight need three. The implementation may have
conflicts, unequal groups, repeated programs, deferred checks or
interactions. It makes no guarantee of recovery. If all hypotheses
are contradicted it can return to ordinary search. The system still
runs the actual tests and uses the regular acceptance policy.

### Protocol

* Use the [nine libraries and history generator](separation.py) without
  changing the four workers or the 48 public examples per file. Use
  two faults per file. The initial development trials on seeds 378001
  through 378012 informed the design. A prototype located all six
  original solutions known to be reachable in this set within 48
  proposals. Compare on the previously exposed 381001 through 381012
  and separately on **384001 through 384012**. Only the latter seeds
  are new. Library source, examples and injection process are familiar.
* Use 48 additional programs per strategy. Evaluate at four, eight,
  sixteen, twenty-four, thirty-two and forty-eight proposals. Measure
  the current command, the earlier solver with adaptive fallback after
  four proposals, a version with attributed experiments but no binary
  questions, ordinary adaptive, paired, copying, the explicitly scoped
  version and a simple mapped index-order search. The last three know
  which test belongs to each file. Automatic search receives only
  numbered tests and shuffled files. All conditions have one additional
  joint test. The gate remains the same as in the first comparison.
* Record all requests, including failed searches, invalid proposals,
  planning, worker and check time. Preserve the public decision set
  before testing every nomination on the same 576 additional examples.
  Recheck feasibility after nomination by comparing the original
  implementation to single edits and pairs. Separate reuse from
  execution and include all input checks. Search and grading add
  zero inference calls. Host load and the experimental code used to
  generate these tasks limit performance conclusions.

This builds on [constrained locating arrays](https://arxiv.org/abs/1801.06041)
and [detecting arrays](https://arxiv.org/abs/2110.06449), which use
structured tests to identify faults despite restrictions on possible
combinations. Here each Boolean test can give an answer to a different
question in the same program. The practical hypothesis is that a
small number of deliberately mixed reruns can recover the value of
a manually supplied test map. No claim of a new general theorem or
unprecedented technique is intended.

## Record before grading

Commit `28d60a7` fixed the planner. The canonical public record
has SHA-256 `d8895c9c1f8b693b203434c0fd1ef86c506fb8a7beb78652a32d6715239fd369`.
All 24 pools failed as submitted. Of 12 earlier pools with 2,154
distinct initial trees summed across pools, automatic search nominated
six, the version without split questions nominated two and each mapped
search nominated seven. On 12 fresh pools with 2,135 initial trees these
counts were eight, four and nine. The four remaining strategies nominated
nothing on either set. These are public choices before reserved grading.
The [record](results/locating-search.json.gz) contains the observations
for **all** 9,119 distinct trees summed across the 24 pools.
