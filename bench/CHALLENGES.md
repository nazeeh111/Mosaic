# Can simpler methods or new tests change the conclusion?

## Planned checks after observing two positive results

The first [adaptive recovery](PARTIAL.md) to pass all mapped tests was
Django 14140. The [assignment experiment](ANALOGY.md) recovered Django
13406, a known development case. We know the winning patches, the input
sets, and the mapped test results on both. Compare the two repairs
separately. Neither follow-up will replace the earlier scores.

### Check the behavior of reconstructed queries

Django 14140 has 205 mapped tests. All eight input versions missed two
of them. The adaptive proposal passed twice, but the proposed condition
for a single child excludes a query object and then checks for a query
object or a list. This may treat lists differently from tuples.

Build SQLite rows with ordinary fields and with field names that also
identify query construction options. Exercise empty, nested, expression,
tuple and list conditions, with both connectors and negations. First
check that the original condition is a usable filter. Compare its ordered
row IDs against a round trip through `deconstruct()` and against operations
with an empty condition. Check preservation of the child sequence
separately from query behavior. Record errors and all disagreements.
Run the base, September terminal, original winner and upstream reference.
Duplicate the last two in fresh interpreters. The known shape of the
winner motivated the list cases. These are diagnostic inputs.

A discrepancy that changes selected rows is consequential even if the
representation is undocumented. Report which forms occur in the supplied
upstream tests. Never count an exception as a passing selection.
If we derive another candidate from this feedback, score it separately.

### What could a simpler search recover?

For each of the two issues, import the exact same distinct patches,
including every eligible older input. Enumerate all ordered clean
pairwise Git merges. As in the [earlier comparison](BOUNDS.md), enumerate
all compatible subsets of token and whole-line edits supported by at
least two distinct patch texts. Also try deleting one original edit at a
time from each submitted implementation. For 13406, complete the static
assignment list beyond the four-proposal cap so a ranking advantage
cannot be mistaken for a new edit vocabulary.

Count clean and conflicting merges, original and repeated outputs, unique
new candidates, search and grading time, unknowns and failures.
Grade the union of new versions on the full mapped tests. Confirm every
apparent success after applying the Git patch in a fresh checkout.
The purpose is to determine whether any result was **available**
to these methods. They can use more tests than the actual searches.
If a generator produces more than 128 distinct additional programs,
retain the first 128 in ascending tree digest order and explicitly
withdraw any impossibility claim for that generator. Do not call
these methods reproductions of another published repair system.

## Second hypothesis after the counterexample

A list representing a field test can be a valid input to the original
query. Fields named `_negated` and `_connector` collide with options of
the query constructor when moved to named arguments. The first
recovery lost such filters in 40 SQLite comparisons. That result
motivates the following development experiment. Use an alternative
which can operate even if every submitted fix is wrong in the same
way.

Use the ten calibrated pools from the original twelve assignments.
Count support by distinct implementations. Look for conditionals in
the common base that multiple attempted repairs touched. Restrict the
experiment to choices between assignments to local variables, including
nested conditionals, with at least one shared assignment target. Keep
either observed body and remove the conditional around it. Require the
transformed syntax tree to be exactly that operation. Prefer broader
support, then fewer indexing operations in the retained body and then
the default branch. Test at most four distinct proposals, stopping at
the first public success. Keep failures and abstentions. Use the
original reserved tests twice on acceptance and repeat the extended
query grid on 14140. Compare the same ordering without any localization
from the attempted edits under the same budget. Report which alternatives
would have produced the same answer. Include setup and validation costs.
This is a post hoc test on known assignments. No new model inference.

[Kali](https://people.csail.mit.edu/rinard/paper/issta15.pdf) already
showed that removing behavior can pass weak tests. Deletion by itself
does not establish correctness or novelty. This comparison asks whether
the sites of unsuccessful edits help locate a simpler implementation.

## Why the 205-test answer failed a stronger check

[The SQLite fixture](query_conditions.py) used ordinary fields and two
legal field names that double as query options. It first executed
each direct filter against four stored records. It then compared a
round trip through `deconstruct()` and four ways of combining the
condition with an empty one. Twelve input forms, two connectors and
two negation settings gave 48 starting queries and 240 comparisons.

| Version | Database differences / 240 | Noncanonical representations / 48 |
| --- | ---: | ---: |
| Unmodified base | 100 | 36 |
| September submission | 40 | 16 |
| Original adaptive answer, twice | 40 | 16 |
| Historical reference, twice | 0 | 0 |

The base differences include 20 exceptions. The 40 differences for
each of the other failing programs were concrete wrong row sets. The
submission mishandled tuples. The adaptive answer mishandled lists.
A direct condition for the field `_negated` selected rows 2 and 4.
Reconstruction turned the field into an option and returned all four
rows. The historical implementation preserved the filter. The added
list cases were outside the original tests. These are repeated forms
of one defect, not 40 independent issues.

[The observations](results/conditions.json) include the direct row IDs
and every difference. The initial six grid executions cost 242.0 wall
seconds and 8.7 CPU seconds. Run `python3 -B -m bench.condition_check`
after preparing the [partial study](PARTIAL.md#reproduce).

## What survived the stronger tests?

The revised repair removes a special case from `Q.deconstruct()`. It
keeps the existing code that passes children as positional arguments,
including when there is only one child. All eight distinct failed programs
edited this conditional. The original code supplied the replacement text.
The failed edits supplied evidence about **where to try a change**.

We tried a second way to simplify the program by deleting one edit from
an existing submission. One deletion passed the 205 mapped checks twice
and the first SQLite grid twice. It still indexed a nested query when
the child had length two. That observation motivated a second diagnostic
grid with one to four leaf predicates, one to three nesting levels, both
connectors and both negation settings. An independent integer comparison
determined the expected row IDs for all 48 direct queries. Each query
then underwent five operations, including a reconstruction and two copies.

| Version | Mapped checks passed | First grid differences / 240 | Nested grid differences / 240 |
| --- | ---: | ---: | ---: |
| September terminal | 203 | 40 | 0 |
| Original adaptive answer | 205 | 40 | 0 |
| Delete one submitted edit | 205 | 0 | 12 |
| Keep the existing default branch | 205 | 0 | 0 |
| Historical reference | 205 | 0 | 0 |

All twelve new differences were `TypeError` exceptions. They came from
four queries with two leaf predicates and one nesting level. The default
branch and the historical reference had different source bytes. Their
observations agreed on both grids, including the representation check.
The diagnostic grids were developed after seeing the candidates. Neither
grid establishes correctness outside these cases. The original adaptive
score and its counterexample stand.

[Default branch](results/conditions-repaired.json) ·
[Deletion](results/conditions-deletion.json) ·
[Nested operations](results/conditions-nested.json) ·
[Independent predicate](query_nested.py)

The default branch follow-up added two executions costing 99.8 wall
seconds to the original six. The separate eight-run deletion exercise
used 302.2 wall and 10.5 child CPU seconds. The ten-run nested exercise
used 298.0 wall and 12.0 child CPU seconds.

### Did the failed edits help?

[The follow-up study](results/branches.jsonl) used the same twelve
assignments. Two were still unscored. Both methods solved 14140 on
their first proposal. Neither solved any other assignment. Searching
the same files without looking at the edited sites worked just as well
on 14140. The difference was how often each method tried other programs.

| Ordering on the ten calibrated cases | Probes | Missing verdicts | Probe wall seconds | Probe CPU seconds |
| --- | ---: | ---: | ---: | ---: |
| Sites touched by at least two distinct versions | 1 | 0 | 99.1 | 2.7 |
| All eligible sites in the same files | 35 | 2 | 1,473.9 | 57.7 |

The localized method abstained on nine assignments. Both unavailable
probes were on 15563. Before comparing costs, add 122 shared grading
calls to **each** method, including the original versions and two
acceptance runs. These cost 5,383.5 wall and 309.7 child CPU seconds.
Joint plan preparation took 1,002.5 wall seconds. The study reused
the original inputs and calibration from [the primary trial](PARTIAL.md).
It resumed from completed measurements after an interruption. Unfinished
process time is unknown. Timings on this shared host varied substantially.
These are per-method charges for recorded work. They exclude agent
generation, setup and download times. No extra inference was used.

This experiment used location support alone. The CLI also checks
function scope and collects a profile before prioritizing this operation.
The CLI can spend any remaining budget on other search methods. The
study's abstention count therefore describes this specific rule.

### Which other searches could reach a passing program?

All the following candidates had access to the full mapped tests.
Sizes count distinct **new** programs. Every public success was repeated
in a fresh checkout. No generator hit its cap.

| Search | Django 13406 | Django 14140 |
| --- | ---: | ---: |
| Clean Git merges, new programs | 13 | 16 |
| Clean / conflicting merge orders | 26 / 16 | 32 / 24 |
| Repeated token or line edits, new programs | 0 | 0 |
| Delete one submitted edit, new programs | 13 | 9 |
| Static assignment substitutions, new programs | 8 | Outside this comparison |
| Distinct new programs across methods | 34 | 25 |
| Mapped successes repeated | 1 | 1 |

For [13406](results/alternatives-13406.json) the single success was
the fifth static assignment, the same patch that coverage ranked first.
For [14140](results/alternatives-14140.json) the single success was
the deletion that failed on nesting. Neither Git nor recurring edits
found a new passing program on either issue. Two 13406 and four 14140
deletions had no usable test result. Separate compilation under Python
3.11.15 found syntax errors in all six. The bases and the two winners
compiled. The original verdicts remain unknown. See
[13406 syntax](results/syntax-13406.json) and
[14140 syntax](results/syntax-14140.json).

Search preparation cost 34.1 and 32.7 wall seconds respectively.
The 35 and 26 grades including confirmations cost 2,048.6 and 2,580.8
wall seconds, or 73.1 and 77.0 child CPU seconds. Standalone syntax
checks took another 4.5 and 2.5 wall seconds. We have no reliable
dollar totals for the original submissions.

## Replay the twelve submissions

The public [CLI result](results/filter-cli.json) used the pinned Django
commit `45814af6197cfd8f4dc72ee43b90ecde305a1d5a`. One trace and eleven
archived patches produced fourteen snapshot events and eight distinct
trees. The unmodified repository passed none of the four public checks.
Each submitted tree passed two. One base profile linked the two
uncovered tests to the shared conditional. The first proposal passed
all four and two fresh confirmations. The separate gate counted each
of the two 240-comparison grids as **one** check alongside 205 mapped
tests. The original trees scored 204/207 each. The new patch scored
207/207 twice.

Recovery took 671.3 seconds internally and used 13 test processes
including one profile. Summing the CLI commands gives about 44 minutes,
including 30.4 minutes in certification and excluding initial downloads.
The stage times in both CLI receipts come from the recorded command timings.
The September trace reported 28 original calls over 93.1 seconds.
The other submissions lack comparable usage data. Both here and in
the [fresh 13406 replay](results/query-replay.json), the recovery
process made zero model calls. No third-party replication is claimed.

For the offline checks, run

```sh
python3 -B -m unittest discover -s tests -p test_partial.py -v
```

For a new execution, use the [dependency setup](README.md#reproduce),
one absolute `MOSAIC_BENCH_DATA` directory, the archive indexes from
`python3 -B -m bench.regression_states` and the pinned Python 3.11
interpreter. Run in a disposable environment without credentials.

```sh
python3 -B -m bench.partial fetch 14140
python3 -B -m bench.query_recovery fetch --case 14140
```

Inspect the printed patch, trace and test paths including the older
submissions. Then run

```sh
python3 -B -m bench.query_recovery run --case 14140
```

The runner checks input identities, the patch and the audit decision.
A repeated invocation can reuse a completed report. To measure a
fresh run, give both `fetch` and `run` the same new `--root` directory.
The first query study and both wider comparisons need the
[full partial study](PARTIAL.md#reproduce) and the
[assignment plans](ANALOGY.md). Once prepared, run

```sh
python3 -B -m bench.partial_bounds prepare
python3 -B -m bench.branch_study prepare
```

Review generated patches under `partial-bounds` and `branch-study` in
the data directory. Then run

```sh
python3 -B -m bench.partial_bounds run
python3 -B -m bench.partial_bounds syntax
python3 -B -m bench.branch_study run
python3 -B -m bench.branch_study evidence
repair="$MOSAIC_BENCH_DATA/branch-study/14140/7f376b47a0eb4985cae9804d267a1c11303603e92d342fa5547ccd20b49d51a5.patch"
drop="$MOSAIC_BENCH_DATA/partial-bounds/14140/e2987dae65caccc31dfb555c3d95f2551066b4b81da54817ab9f9b923ea1bc74.patch"
python3 -B -m bench.condition_check --input "$repair"
python3 -B -m bench.condition_check --input "$repair" --nested
python3 -B -m bench.condition_check --root "$MOSAIC_BENCH_DATA/drop-grid" --input "$drop"
```
