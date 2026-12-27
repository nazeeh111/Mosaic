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
