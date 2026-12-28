# When a failed edit contains a smaller useful operation

## Motivation and exposure

Three [Django issues](REBASE.md) illustrate different ways edits can
hide a useful operation. We read the submissions, public checks, some
public measurements and the upstream test names. The upstream controls
have run. The primary search is frozen. No graded candidate on the new
five-issue panel has been used to choose the rules below. This is a
**development follow-up** even if a proposal succeeds on its first try.
Keep all five cases. Keep the original result separate.

* On 14608 two workers add the same keyword to different calls. One
  of them also edits an initialization. A first proposal from the
  simpler three-way method passed every public check. Which changes
  should we carry over when the workers reach different sites?
* On 15741 a failed version inserts a conditional call to a conversion
  function. A different version independently tries to convert the same
  parameter. One guard raises a type error. The original edit vocabulary
  treats the entire insertion as a unit. Does its body work on its own?
* On 15916 one version adds an optional field to a record and also
  writes the corresponding field on a receiver. The second write can
  undo the first. Does deleting a possible overwrite preserve the
  intended use of the value?

[Systematic editing](https://www.microsoft.com/en-us/research/publication/systematic-editing-generating-program-transformations-from-an-example/)
learns transformations from examples. [Kali](https://people.csail.mit.edu/rinard/paper/issta15.pdf)
is a reminder that deleting behavior can fool tests. Here the units
are proposed by failed patches. These rules operate on added code only.
None establishes a causal effect without execution.

## Test before integration

Construct up to four novel proposals per arm, without calls to a model,
using only the original attempts, repository base and public observations.
First consider identical keyword additions at different call sites when
the two programs have complementary measured gains. Transfer just those
additions. If some check has never passed, try either removing a new
attribute write that could overwrite another added write to the same
field or keeping an inserted guarded assignment without its condition.
Limit the latter to a conversion of the assigned name, where another
donor independently attempted to transform the same name. The source
and destination may be different revisions. Roles follow exact source
changes. Independent support for ranking need not supply any bytes.

Keep both simpler competitors. Remove one existing edit at a time,
and separately try the body of each inserted one-statement conditional
on its own. Use the same small budget and input order. Preserve any
public pass including one found among the inputs. Charge the original
measurements, failures, proposal generation and every independent
check. Compare at one and four calls. Grade every proposed public
success using the [fixed test mapping](fresh-methods.json) and repeat
accepted patches in a fresh checkout. Never use grading results to
modify the frozen policies. List any broken trials. For a claim that a
combination needs more than one worker, withdraw each contributing
worker and rerun the rule. Contrast with the ordinary search space
and the cheapest simpler method. Exact source equivalence to an upstream
repair can be checked only after proposals close.

The guards in the input can be important. A conversion may be lossy,
and two identically named fields may serve unrelated objects. Keep these
operations experimental until measured. A developer must review a patch
before accepting it. A separate issue is whether projects supply any
evidence for such rules often enough to justify maintenance.

### One-proposal product replay

The initial experiment above left 15916 without a guided nomination.
The changed read was a prefix insertion like `view.` in front of an
existing field name. Looking only for a complete field expression in
the inserted text missed it. Check the reconstructed syntax at changed
lines instead. Preserve the original miss. For the first two operations,
limit keywords to the same call name and conversions to corroboration
in the same function. A peer vote for a conversion is distinct from
bytes actually contributed.

For this development test, import every eligible original from 14608,
15741 and 15916 through a new local Git state. We already know the
earlier public and independent outcomes. The first two cases are
positive controls. The third tests the changed extraction. Use
`recover --propagate --budget 1 --no-reduce`, with two fresh full public
confirmations. Require all input measurements to match their sealed
values, replay the offline audit and grade new answers in two fresh
checkouts on the previous gate. Retain failed attempts. Cases with
a selected input (14155) or a missing interface name (14725) remain in
the original five-case experiment but do not test this implementation
change.

### Separate behavior challenge

An independent agent was asked to write additional examples using
only the three issue descriptions and untouched base APIs. The agent
reported no access to the proposed implementations, reference behavior
or existing tests. Its driver reproduced 22 observations twice on the
bases. The submitted file digest was
`91321e6b91dccddb368c17bc8992f4b8f24ef7d3335ab8b63604cc81fce8a0b8`.
The [published driver](fixtures/django_observe.py) has the same parsed
syntax tree after formatting and lint comments. This is a separate
reader in the same project. No independent laboratory has replicated
the work.

The CLI has now produced three different-from-input answers, each on
the first proposal, passing 75, 32 and nine upstream methods twice.
Capture exact outputs from the base, answer and historical implementation
in separate processes. Repeat the answer and the historical control
after new Git applications. Compare full records, including exception
types, escaped text, callback order and validation results. Report
discrepancies before considering any further changes. Repeating the same
poor result does not make it correct. Never count a difference from the
historical version alone as proof of a behavioral failure.

Also check how often the recovered source already occurs **outside**
the eligible failure pool. Attempt to apply the target file from every
prediction in the 30 archives for each case, including reported successes.
Compare byte identity and Python syntax trees. Retain missing and
unusable inputs. These checks can find a match in a submitted file.
They cannot exclude a match in unseen worker history.

## Results

[Observations and costs](results/projections.json.gz) ·
[Recount](verify_projections.py) · [Source reconstruction](rebuild_django.py)

### The first comparison on all five issues

| Method | New | Rejected | Miss | Proposals | Public / gate | Search s | Gate s | Child CPU s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Smaller edits with evidence | 2 | 1 | 2 | 4 | 65 / 65 | 1,524.4 | 3,110.0 | 193.1 |
| Keep conditional bodies | 1 | 1 | 3 | 4 | 65 / 63 | 1,538.5 | 2,823.4 | 184.1 |
| Drop one edit | 0 | 1 | 4 | 14 | 75 / 61 | 1,749.3 | 2,746.9 | 190.7 |

Both new repairs were the first proposal on their respective tasks.
Increasing the budget to four added no success. All three methods
selected a public pass on 14155 that failed independent tests. The
guided method found nothing for 15916 and failed on 14725. All use
the original measured controls, submitted programs and shared checks
at their original costs. Search time includes generating the short
list. The new independent repetitions for 15741 added 98.6 seconds
of checkout preparation, separate from gate execution. See the
[primary cost model](REBASE.md#work-charged-to-each-policy) for shared
setup, missing prices and limitations. These are development results.

On 14608, removing either contributing source tree stopped the keyword
rule from nominating the answer. On 15741, one submission supplied all
the bytes. A second one supported trying the change. Removing either
stopped the guided nomination. Keeping conditional bodies without that
support also worked, so the second input was unnecessary for that
simpler procedure.

### The integrated CLI on three selected issues

We corrected the field-read detection after the first comparison.
The opt-in `--propagate` search succeeded on all three **selected
development cases** with one proposal each. These are two positive
controls and one diagnosis-driven revision. The five-case comparison
above is unchanged.

| Issue | Patch operation | Public processes | CLI s | Audit s | Gate tests per run | Two gates s |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 14608 | Keep the same keyword at two sites | 7 | 372.5 | 16.0 | 75 | 181.9 |
| 15741 | Keep the conversion inside the failed condition | 7 | 275.9 | 7.6 | 32 | 74.8 |
| 15916 | Drop the new assignment overwriting a field | 20 | 917.7 | 50.7 | 9 | 46.0 |

Each run checked the same eligible originals, one proposal and two
full confirmations. The CLI observed the same input outcomes as the
sealed search. Its decisions passed offline replay. Gate columns cover
two fresh Git applications per proposed solution. Git setup added
463.0 seconds across the three tasks, and the six independent checkouts
added 246.1 seconds. These additional runs had no worker invocations
and zero recovery model calls. End-to-end agent prices and original
generation times remain unknown.

On 15916, the worker copied the field from the form's metadata, then
overwrote it with a default before use. The new search used the
reconstructed expression to detect a read split across an insertion
and unchanged source. The candidate retains only two edits from one
Amazon Q Developer Agent submission. All sixteen eligible programs
failed at least one independent test. The repair passed all nine twice.

### Additional checks and the wider roster

The separate reader's 22 observations checked rendered formset
errors, cold-cache format lookup and actual validation and callback
ordering through several form factories. The unchanged bases differed
from the reference in five of five, six of twelve and five of five
observations respectively. The three CLI answers agreed exactly with
the corresponding reference on every observation twice. Fifteen runs
used 209.2 seconds plus 627.8 seconds preparing checkouts. These checks
do not cover all behavior, including warm caches or persistent writes.

| Issue | Submitted files reconstructed / 30 | Same bytes | Same Python syntax |
| --- | ---: | ---: | ---: |
| 14608 | 26 | 7 | 9 |
| 15741 | 27 | 0 | 0 |
| 15916 | 28 | 0 | 0 |

The three answers differ from every eligible program and from the
upstream implementation. The **seven exact matches on 14608** all came
from reported successes that were excluded from the failure pool.
This case shows reconstruction from failed submissions, not a previously
unknown fix. Across the three tasks six file projections could not be
applied and three made no change to the declared file. Syntax comparison
uses the Python syntax tree without source locations. It cannot identify
every equivalent implementation. Unseen intermediate edits remain
unknown.

## Reproduce

Recount the results offline on current main.

```sh
python3 -B -m bench.verify_fresh
python3 -B -m bench.verify_projections
python3 -B -m unittest discover -s tests -p test_fresh.py -v
```

For an independent byte reconstruction, prepare the
[primary inputs](REBASE.md#reproduce) with `bench.fresh_pool --download`.
The next command reads the pinned archives, applies just the declared
file from each submission and uses [byte ranges](fresh-recipes.json)
to rebuild all three solutions. It runs neither the search engine
nor any of the submissions. Git reapplies the generated patch and the
checker compares both source and patch digests. Use a new destination.

```sh
python3 -B -m bench.rebuild_django --out work/reconstructed-django
```

The recipes reproduce sealed results. They never enter search. The
three source trees can also be reviewed and tested independently
using the original commits in [the task manifest](fresh.json).

### Native rerun

Use a new data directory with the pinned dependencies. Set
`MOSAIC_BENCH_DATA` to the same absolute directory across checkouts.
Use an isolated, credential-free environment and inspect new proposals
before executing them. This follow-up reuses the frozen primary records.
Keep it separate from a fresh primary trial. On current main run

```sh
python3 -B -m bench.fresh_pool --download
python3 -B -m bench.verify_projections --stage "$MOSAIC_BENCH_DATA/fresh"
```

Then run the [projection study](project_study.py) from `e289c56`.

```sh
python3 -B -m bench.project_study prepare
# Review the resulting candidate files before execution.
python3 -B -m bench.project_study measure
python3 -B -m bench.project_study grade
```

Run the [integrated comparison](fresh_cli.py) from `7cd745b` and the
[additional checks](project_challenge.py) from `af6732e`. Use the same
absolute paths to the data, CLI ledger and probes for these commands.

```sh
python3 -B -m bench.fresh_cli recover --out "$MOSAIC_BENCH_DATA/cli"
python3 -B -m bench.fresh_cli grade --out "$MOSAIC_BENCH_DATA/cli"
python3 -B -m bench.project_challenge --cli "$MOSAIC_BENCH_DATA/cli" \
  --out "$MOSAIC_BENCH_DATA/extra"
```

To compare your own rerun, check out current main. The verifier
requires the same source and patch identities. `--replay` permits
new report IDs, which include timings. Packing checks those IDs
against your actual local CLI reports.

```sh
python3 -B -m bench.rebuild_django --record "$MOSAIC_BENCH_DATA/roster.json"
python3 -B -m bench.verify_projections --replay --pack "$MOSAIC_BENCH_DATA/fresh" \
  --cli "$MOSAIC_BENCH_DATA/cli" --challenge "$MOSAIC_BENCH_DATA/extra" \
  --roster "$MOSAIC_BENCH_DATA/roster.json" --file "$MOSAIC_BENCH_DATA/rerun.json.gz"
```
