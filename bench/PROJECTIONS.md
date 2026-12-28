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
