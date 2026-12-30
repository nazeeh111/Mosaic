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

## Results

The [public choice record](https://github.com/nazeeh111/Mosaic/commit/ed2b08e91a32ca48a4b3740846dc11835d9da828)
was committed locally before reserved grading started. GitHub publication
followed later. The grade regenerated every history, replayed all choices,
and checked all 16 distinct nominations across the two cohorts. All 16 passed
the 576 reserved examples for their pool. The same examples recur across
pools. These 9,216 successful comparisons are dependent.

### New seeds

Each cell through 48 is the cumulative number of accepted programs on
12 tasks for that budget. Each task contributes at most one. Every
method starts with all 2,135 initial observations summed across tasks.

| Method | 4 | 8 | 16 | 24 | 32 | 48 | Misses at 48 | Proposals | File evaluations | Wall / CPU seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Copy with map | 0 | 0 | 0 | 0 | 0 | 0 | 12 | 0 | 1,652 | 14.28 / 0.70 |
| Index order with map | 0 | 0 | 1 | 5 | 6 | 9 | 3 | 397 | 2,603 | 79.47 / 3.03 |
| Support order with map | 0 | 0 | 1 | 6 | 7 | 9 | 3 | 370 | 2,449 | 104.21 / 3.68 |
| Adaptive | 0 | 0 | 0 | 0 | 0 | 0 | 12 | 576 | 1,814 | 507.95 / 18.45 |
| Paired | 0 | 0 | 0 | 0 | 0 | 0 | 12 | 576 | 1,814 | 127.58 / 4.88 |
| Earlier automatic | 0 | 0 | 0 | 0 | 0 | 0 | 12 | 576 | 2,042 | 479.77 / 17.55 |
| Without splitting | 0 | 0 | 0 | 1 | 1 | 4 | 8 | 533 | 3,181 | 115.54 / 5.06 |
| Automatic | 0 | 0 | 1 | 3 | 6 | **8** | **4** | 420 | 2,465 | 94.54 / 3.68 |

The new automatic planner spent 95 proposals on splits. It recovered all
four pools solved without splitting plus 384002, 384004, 384009 and
384011. Both versions missed 384001. With 24 proposals, the default
for `mosaic rescue`, automatic recovery solved three of twelve.

### Earlier seeds

The earlier automatic method, copying, adaptive and paired search again
missed all twelve cases. The latter two used all 576 proposals each.
The earlier automatic search used 576 and copying made no new program.
The corresponding wall and CPU seconds were 653.36 / 19.69, 17.11 / 0.81,
680.78 / 20.51 and 164.65 / 5.42 respectively.

| Method | 4 | 8 | 16 | 24 | 32 | 48 | Misses at 48 | Proposals | File evaluations | Wall / CPU seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Index order with map | 0 | 0 | 1 | 3 | 3 | 7 | 5 | 440 | 2,647 | 139.71 / 5.29 |
| Support order with map | 0 | 0 | 1 | 6 | 6 | 7 | 5 | 402 | 2,519 | 138.51 / 5.10 |
| Without splitting | 0 | 0 | 0 | 0 | 0 | 2 | 10 | 565 | 3,236 | 191.28 / 6.83 |
| Automatic | 0 | 0 | 1 | 2 | 6 | **6** | **6** | 436 | 2,537 | 139.84 / 4.71 |

### Paired audit

Automatic search missed two pools where the original code was
reconstructible from the supplied edits. Both mapped controls succeeded
on 381009 and 384001. The version without splits reached 381009 at
proposal 47. No policy solved any of the eight remaining pools where
at least one original component was absent up to two edits. Another
implementation could still work. Inspection of original code was a
post-selection diagnostic.

The cohorts share nine functions, the worker rules, the example panel
and a fault generator. The second cohort varies only the seed. Every
pool has a useful decomposition by file. No deployment estimate or
claim of an advantage on ordinary mixed repositories follows.

### What the clocks include

The table charges each policy for planning and its distinct file
evaluations, including the inputs, on successes and misses. The same
measurement can serve several policies. Add 18.36 / 1.08 seconds for
generating the fresh histories and 25.43 / 1.25 for the earlier ones.
Fresh validation took an additional 0.77 / 0.08 for automatic, 0.50 / 0.04
without splitting and 0.84 / 0.09 for either mapped search. Earlier
validation took 1.23 / 0.08, 0.37 / 0.03 and 1.34 / 0.10 respectively.

Physical time including shared work across all policies was 3,477.27 /
117.32 seconds for search and 3,303.33 / 115.43 for grading, including
reconstruction, replay and diagnostics. The outer invocations measured
3,518.11 / 119.11 and 3,324.97 / 116.37 respectively. The outer clocks
are author-reported. Host load varied substantially. Hardware prices,
downloads, setup of the host environment and earlier development work
are outside these figures. All workers and strategies used zero inference.

### Reproduce

Run `python3 -B -m bench.verify_locating` on a current checkout.
The standard-library verifier checks the published hashes, rebuilds
public verdicts, verifies that some check could support each logged
split from earlier observations, and recounts the budget curves,
losses, validation and costs. The compact record omits the identity
of the split check. The verifier cannot identify it uniquely or
independently establish that a recorded test was actually executed.

For a new execution use the [frozen implementation](https://github.com/nazeeh111/Mosaic/tree/28d60a7ef2c81631f0da0b4e5a8c73c5bc399257),
Python 3.14.7 and the [same reviewed library inputs](learned_order_inputs.json).

```sh
python3 -B -m bench.locating search work/locating
python3 -B -m bench.locating grade work/locating --public work/locating/locating-search.json.gz
```

With the current verifier, point `--public` and `--grade` at those two
new files to check the rerun with its own timings. Keep both records.
