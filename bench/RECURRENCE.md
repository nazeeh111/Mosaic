# How often do these edit patterns recur?

The controlled experiment repeatedly changes the same functions. This
screen asks how often prior failed patches on *different* public issues
could plausibly help. It measures overlap in submitted text, not
whether a test improved. The votes in the product require additional
evidence from execution.

Use all 30 [pinned prediction archives](EXPANSION.md) and the 500
Verified issue IDs in the complete October 2024 Agentless GPT-4o archive.
Include a submission only when the outcome file puts the issue in
`applied`, it is not resolved, and there is no declared execution,
timeout, reset or installation error. Require one nonempty prediction,
up to 12,000 characters, consisting solely of modifications to existing
Python files outside test directories. Retain exclusions by reason.
Count distinct submitted texts separately from predictions.

For each equal-height replacement block in a unified diff, use the
product's token alignment to extract individual changes. Require two
nonblank alternatives on one line and the same path. Hash both orders
as one pair. Count how many issues have a pair seen on any other issue
in the same repository. This all-to-all comparison even allows later
issues to supply the pair. Also count recurrence between submissions
within a single issue. Record the stricter counts when an entire
changed line is the unit. These are descriptive counts. Approximate
alignment in diff fragments, repeated lines, renamed files, lack of
base checkout and outcome errors prevent treating a match as proof.

Separately count potential sources for the opt-in Python rules. Look
for the same trailing literal default inserted on a single-line
function definition in two or more different submitted patches to one
issue. For the other rule, look for edits of the same line starting
with a raise statement in at least two different submissions.
These filters can miss multi-line definitions and overcount sites
when an unrelated part of a patch distinguishes two submissions.
Check only the existence of evidence at this stage. They do not
establish a direct wrapper, a matching later guard or a useful result.
Django 15103 and SymPy 15809 are known positive controls. They must
not be counted as fresh applications. The previous 20-pool screen
found no additional proposals. Freeze this procedure before computing
the archive-wide counts. Read no reference implementation or hidden
test to do the scan. Do not execute agent code.

### Missing status field

The first read stopped before reporting any counts. Only six archives
supply `applied`. The other 24 have three lists for missing generations,
missing logs and resolved issues. Keep the original requirement for the
primary screen. All 500 rows in an archive without `applied` count as
unknown application. Also run a wider screen, using the other 24 sources
only when the prediction is present, unambiguous and absent from all
three lists. Label those applications unconfirmed. A missing status is
never an executed failure. Report both populations. Do not merge their
counts. The two examples may be unavailable under the primary filter.

## Findings

The primary screen retained 1,483 predictions with an application
record. They corresponded to 1,480 distinct submitted texts on 444
issues. Seven issues had a matching token edit on a different issue
in the same repository. Only three had an entire matching line change.
On the wider screen the figures were 15 and 11 issues, respectively.

| Coverage | Reported applications | Including unconfirmed |
| --- | ---: | ---: |
| Archive–issue rows | 15,000 | 15,000 |
| Eligible predictions | 1,483 | 4,985 |
| Distinct texts summed by issue | 1,480 | 4,859 |
| Issues with an eligible prediction | 444 | 465 |
| Issues with a token pair | 308 | 399 |
| Repeated token pair within the issue | 56 | 174 |
| Token pair on another issue | 7 | 15 |
| Whole-line change on another issue | 3 | 11 |
| Multiple patches with the same default | 1 | 1 |
| Multiple patches touching the same raise | 14 | 30 |

Django 15103 was the only trailing-default hit in either screen.
The second filter includes SymPy 15809 but also counts any repeated
edit of a raise line, including functions with no matching return.
A qualifying change can be incidental. For example, older Requests
and SymPy submissions moved collection imports to a newer namespace.
Some split changes have no meaning when applied alone.

These numbers are **opportunities for matching**, not successful
transfers. File contents and behavior can differ across commits.
The 24 archives with unknown application contribute 3,502 predictions
only to the wider column. The measurements argue against enabling
failure memory by default across unrelated issues.

[Per-issue records](results/recurrence.json.gz) contain counts and no
source. For each of `token` and `line` the three values count distinct
pairs on that issue, pairs present in two or more different submitted
texts, and pairs occurring on a different issue. Reproduce both screens
with the [archive setup](EXPANSION.md) and the following commands.

```sh
python3 -B -m bench.recurrence --out work/reported.json
python3 -B -m bench.recurrence --include-unconfirmed --out work/wider.json
```
