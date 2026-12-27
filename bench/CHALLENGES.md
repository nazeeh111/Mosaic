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
