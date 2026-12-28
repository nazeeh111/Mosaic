# Repairing gaps outside the donated edits

## Design before execution

The historical expansion study includes two useful development failures.

* On Django 15103 all seven distinct patches add a default to a function.
  Its forwarding wrapper in another module still requires the argument.
  The original issue-only checks and their outcomes are known. No earlier
  method in the study solved it.
* On SymPy 15809 agents change a rejection where a later identical guard
  returns an identity value. Prior crossover found a public and upstream
  pass on its twelfth proposal. That answer had redundant branches and
  initially differed on the wider grid. Matching interpreter seeds later
  removed those differences. The grid and earlier results are known.

Use the *existing* archive pools, file scopes, base commits and public
tests. These are known examples used to design two transformations.
No claim of a new holdout. Both use code in the pinned base and donors
only. Avoid project names, issue IDs or test names in the algorithms.

1. Look for optional arguments added by at least two distinct snapshots.
   Try propagating a literal default through a directly imported forwarding
   function. Require a positional call preserving all arguments and no
   other work in the wrapper. Keep its own annotations and decorators.
   Use an actual improved implementation. When retaining a sentinel default
   such as None prefer a donor that explicitly tests identity with that value.
2. If at least two snapshots edit the same raising statement, find an
   identical guard with a simple return later in the same function. Copy
   that return to the earlier guard. Report the base as the code source
   and the attempts as localization evidence. Compare with deleting the
   earlier check. Neither operation is appropriate without new executions.
3. Apply automatically only by opt-in. Try these proposals when a check has
   never passed. With identical checks and attempts, record where the new
   mechanism abstains on the other calibrated historic, transfer and
   expansion pools. Do not charge an abstention as a success. Use all 20
   scored pools for the eligibility screen. This is not a new benchmark
   of the fallback search. A positive result in any new location requires
   a separate verification before it can count.
4. For the two targeted issues compare full adaptive search, paired edits,
   consensus, whole patches, and crossover with mutation with and without
   the new vocabulary. Reuse original results only as labelled historical
   observations. Budget 12 additional programs per method, including
   reduction, seed 378, with actual execution from fresh Git patches.
   Seal all decisions before independent grading. Retain unknowns, rejected
   programs, shared costs and original charges where known. Use the upstream
   controls, the submitted pool, two fresh confirmations per candidate,
   and a separate wider comparison. No model calls during search.

## Behavioral challenges

For Django, compare the helper, its public filter and template rendering
across omitted, None, empty, ordinary, non-ASCII and markup-bearing IDs,
including false values. Use JSON values with Unicode, quotes, ampersands,
and closing tags. Check for a single element, JSON round trips and rendered
attributes. Compare to the pinned upstream repair. Explicit None and omitted
values are distinct from empty strings. Report any reference disagreement.
For SymPy repeat [the existing grid](expanded_edges.py) on the recovered
source and reference, including subclasses and unevaluated calls. Test
both the returned value and its printed representation. Disclose the
result of the simpler deletion alternative.

## Amendment after the first independent comparison

The first Django solution passed all four mapped upstream tests twice
but differed from the upstream fix on 72 of 216 additional cases.
The reference omits the id attribute for an empty string, False or zero.
The candidate checked only for None. Preserve this as a rejected first
answer. Use one extra public command that checks an empty string through
the helper. A development replay with the extra command has already
matched the 216 comparisons. The other outcomes under this contract
have not yet been measured. The SymPy reference varied on four rows in
two uncontrolled processes. With matched Python hash seeds 0 and 7 the
three nominated outputs all agreed with the corresponding reference.
The differences across seeds involved the returned value, not just
its representation.

Repeat Django from the same sealed original decision for each policy.
Extend the public task with the single new command and reuse only
measured rejections. Use a fresh ledger per method, 12 extra proposals
including reduction, and seed 378. Run adaptive, paired, consensus,
whole-patch union, additive, random and crossover with and without
the larger vocabulary. Charge failed searches, audit, verification of
the runnable handoff on each miss and independent certification of each
proposal. Report the cost of the common discovery and calibration
separately. These are second attempts at a known issue.

For a separate final check generate expected markup independently using
standard library escaping and serialization. Include dates, decimals,
UUIDs and nested JSON. Check the helper, filter and templates both with
and without autoescaping. Require every original input and the earlier
proposed solution to fail this check. Require the historical fix to pass.
Seal all 14 decisions before grading them. Preserve all rejections. These
extra inputs can increase confidence in one repair. The issue and the
kind of missing behavior are now known.

## What survived verification

**Both programs passed their upstream tests on the first proposal.
One failed the wider comparison.** A second search with one more
example repaired that failure. The two issues illustrate mechanisms
on known code. They do not estimate success on unseen issues.

The [full record](results/interfaces.json) includes both measured
pools, costs, nominations, verification results, and a structural
screen across 174 distinct issue–input pairs in 20 calibrated pools.
Only the two motivating issues produced any eligible proposals.
The other 18 were abstentions. The screen used previously recorded
outcomes on inputs. The comparisons below executed the two searches
and their alternatives afresh.

### Django 15103

Seven failed submissions agreed that a helper should accept an omitted
argument. None changed the public filter that calls the helper. The
first reconstruction combined the helper implementation in an
AutoCodeRover submission with the same default applied to the wrapper.
The four mapped tests passed twice. The 216-case check compared the
parsed script element, attributes, escaping and JSON value. It rejected
the reconstruction on 72 cases in each run. The unchanged base missed
120. The distinction was visible even on an empty string.

An [extension](../docs/usage.md) added the single empty-string case.
The revised CLI reused eight prior rejections. It tested the other
implementations with the new default in the filter. The fourth new tree,
using code from Agentless, passed the original tests and all 216
comparisons twice. The newly synthesized edit was absent from all
seven submissions. One submission contained all the donated source
needed by the derivation. The proposal required agreement across
distinct versions, which is a different claim from needing every
version's code.

### SymPy 15809

Seven of the eight distinct implementations touched a raise statement.
A later test of the same condition in the original function returned
the class's identity element. Copying that return to the earlier guard
passed both upstream tests twice. No submitted bytes were needed in
the output. The agent edits supplied the location. The CLI reports
an empty donor map and no cross-run code requirement.

Giving a deletion strategy that same location also worked. Its single
extra probe took 12.43 seconds and independent checking took 194.30
seconds. These figures omit finding the site and the public input
measurements. Plain crossover and mutation worked on proposal 12.
All three answers matched the reference on 996 comparisons at each
of two interpreter hash seeds. The [older comparison](EXPANSION.md)
also found that differences on the original unmatched grid vanished
when the seeds matched. Our first pair of uncontrolled reference runs
differed on four nonempty pairs, including returned values. Thus
agreement is conditional on the seed. No observation was deleted.

## Equal budgets in the first search

Use the same 15 input implementations and a cap of 12 new programs per
issue. The second column counts passes on the mapped upstream suite
and the third requires the additional checks. Each row pays for both
problems, including failed experiments and any deletion attempts.
The expanded vocabulary includes the new edits. Only adaptive search
uses their dedicated ordering. The original arms use the previous
vocabulary. Whole unions and consensus use their own restricted sets.

| Search | Upstream / 2 | Wider / 2 | Proposals | Public / gate calls | Charged s | Child CPU s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Adaptive, expanded | 2 | 1 | 3 | 20 / 21 | 609.68 | 66.16 |
| Adaptive, original | 0 | 0 | 24 | 41 / 17 | 759.39 | 90.61 |
| Matched pairs, expanded | 0 | 0 | 24 | 41 / 17 | 774.77 | 89.81 |
| Matched pairs, original | 0 | 0 | 24 | 41 / 17 | 775.10 | 89.81 |
| Whole unions, expanded | 0 | 0 | 14 | 31 / 17 | 648.02 | 76.06 |
| Whole unions, original | 0 | 0 | 14 | 31 / 17 | 642.01 | 76.06 |
| Consensus, expanded | 0 | 0 | 2 | 19 / 17 | 492.30 | 57.81 |
| Consensus, original | 0 | 0 | 2 | 19 / 17 | 492.69 | 57.81 |
| Evolution, expanded | 0 | 0 | 24 | 41 / 17 | 761.79 | 89.31 |
| Evolution, original | 1 | 1 | 24 | 41 / 19 | 762.37 | 93.45 |

Charged time sums the observed public and upstream checker durations
and planning time. Each method pays for shared measurements as if run
alone. The two control calibrations cost another 175.75 seconds.
The matched wider checks cost 64.66 seconds for Django and 256.81
for SymPy across all nominations and controls. The four initial
reference processes cost 65.1 seconds in total. The original Django
negative control stopped on a template compilation error. The checker
now counts that error on the affected examples. That interrupted
process and the initial temporary-directory cleanup failures lack
complete costs. No scores resulted from them. Setup, filesystem work
and these further checks are outside the table.

[Exhaustive static alternatives](results/interface-bounds.jsonl)
received the same inputs and an oracle choice among their own new
trees. Django yielded six clean and 36 conflicting ordered Git merges.
SymPy yielded 14 clean and 42 conflicting ones. Including every
compatible subset of changes repeated in at least two distinct patch
texts, using two decompositions, there were three new Django trees and
eight new SymPy trees. None passed the upstream checks. Generation cost
31.67 seconds and verification including controls cost 405.87 seconds.
These are bounds for the stated methods only. They do not implement
the full PatchFusion algorithm.

## Matched retry after one example

Every method started from the same failed Django decision with seven
inputs. The reference passed 280 independently constructed markup
examples. The base passed 140 and the earlier reconstruction passed
196. Both solutions passed all 280 twice and all original inputs
failed. For the twelve misses the runner audited the report and
reproduced the handoff. Each witness was missing the filter and
template behaviors among the programs that method measured.

| Search | First pass | Proposals | Recovery processes | Total wall s | Total CPU s |
| --- | ---: | ---: | ---: | ---: | ---: |
| Adaptive, expanded | 4 | 4 | 14 | 378.36 | 77.46 |
| Adaptive, original | Miss | 12 | 20 | 430.76 | 76.28 |
| Additive, expanded | 7 | 12 | 22 | 622.45 | 106.52 |
| Additive, original | Miss | 12 | 20 | 532.49 | 77.33 |
| Matched pairs, expanded | Miss | 12 | 20 | 464.23 | 75.04 |
| Matched pairs, original | Miss | 12 | 20 | 402.25 | 74.47 |
| Whole unions, expanded | Miss | 7 | 15 | 374.83 | 58.91 |
| Whole unions, original | Miss | 7 | 15 | 408.24 | 58.85 |
| Consensus, expanded | Miss | 1 | 9 | 252.67 | 40.95 |
| Consensus, original | Miss | 1 | 9 | 255.12 | 39.43 |
| Random, expanded | Miss | 12 | 20 | 631.29 | 77.16 |
| Random, original | Miss | 12 | 20 | 556.46 | 75.04 |
| Evolution, expanded | Miss | 12 | 20 | 507.29 | 76.28 |
| Evolution, original | Miss | 12 | 21 | 403.37 | 74.11 |

Totals include extension, search, audit and rechecking a miss or
certifying a solution. They include parent and child CPU. The matching
grid controls cost a further 15.81 seconds. These are 14 policy
decisions on **one** task. Additive also won with the expanded edits.
The comparison supports the value of the new edit on this case.
It does not establish superiority over additive search in general.

A separate end-to-end CLI run including initialization, all imports,
first search, audit, rejection, extension, second search, audit and
certification took 1,115.77 seconds on Django. Of this, 656.36 seconds
preceded the extension. The one-stage SymPy CLI run took 666.22
seconds. Provisioning is excluded. The original model prices and
generation durations are unavailable. **Total dollar cost is unknown.**
All recoveries, including the failed ones, made zero model calls.
Host contention was substantial. These are local measurements.

## Repeat the experiment

Use Python 3.11 for Django and the legacy interpreter in the
[native setup](README.md#reproduce) for SymPy. Install no untrusted
package. Inspect the pinned upstream test changes and eligible
submissions before execution in your own disposable environment.
The experiment exercises real submitted code. Keep a fresh data
directory and use the same absolute path for all steps.

```sh
python3 -B -m bench.deps
python3 -B -m bench.expand fetch
python3 -B -m bench.sources
python3 -B -m bench.propagation screen
for issue in 15103 15809
do
  python3 -B -m bench.propagation "$issue"
  python3 -B -m bench.interface_check "$issue"
  python3 -B -m bench.interface_replay "$issue"
done
python3 -B -m bench.bounds --expanded 15103 15809
python3 -B -m bench.compare_extension
python3 -B -m bench.interface_evidence --out work/new-interfaces.json
```

The initial comparison used `35e9a99`. The contract retry used
`998269b` and the CLI's measured-improvement logic in `9544e62`.
The published drivers also check the identity of resumed inputs.
Do not mix cached records from different versions. A partial run of
the matched retries requires inspection before using another directory.
To check the retained measurements offline, run
`python3 -B -m unittest discover -s tests -p test_interfaces.py`.
