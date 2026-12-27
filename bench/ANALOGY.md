# Can a check teach a different check how to pass?

## Motivation and scope

No input or search arm solved the first four scored cases in the
[twelve-issue study](PARTIAL.md). On each one there is a test that **no
observed input passes**. Moving the best implementation of that test
between programs is then impossible.

Django 13406 suggests a different experiment. Inside one failed
submission, the check for one query operation and the check for a
related operation visit different assignments to the same attribute.
One operation now passes. The other still fails. Can the successful
operation supply the right-hand side for its counterpart?

The experiment is a follow-up with no change to the original scores.
We inspected the submitted edits, added test lines and some line
coverage for 11820, 13406, 13512 and 15563, including the proposed
correspondence on 13406. These four are development data. Calibration
and some search progress on other cases were already visible. All
twelve assignments, including unusable ones and abstentions, remain
in the report. This is exploratory.

## Fixed comparison

1. Reuse the sealed public verdicts for the base and each input. Pick
   the input that passes the most target checks, breaking ties by the
   number improved over the base and then by original input order.
   Abstain on a public pass, no improved check, no remaining check
   missed by every input, or no matching assignment pair. Unknowns
   provide no evidence of a pass or failure. Do not infer impossibility.
2. In the selected Python changes, look for assignments with the same
   syntactic target in the same enclosing class and file. Both sites
   must have been edited. Permit simple names, attribute chains and
   Boolean or null constants on the right. Copy a single complete
   expression across sites, with no renaming or generated literals.
   The scope is the frozen set of editable files. An attribute can still
   mean something different on the other path.
3. Compare a structural rule using all such directed transfers against a
   rule using one additional public profile of the selected input.
   The source must have a newly passing hit with no failing hit.
   The destination must have a hit from an uncovered test and no green
   hit. Require profile agreement with the ordinary verdicts. Order by
   the number of supporting checks, then source proximity, file and
   lexical location. Keep the same static tie order with no profile.
4. Try at most four new distinct trees per rule. Stop at the first public
   pass. Save both decisions before running any new full-suite grades.
   Reapply with Git and require a second fresh execution on acceptance.
   Charge probes, profiles, grades and failures per arm, including
   inherited work. A new recovery requires every original input to have
   a concrete failure on the full suite. A missing grade stays missing.
   No inference during recovery.
5. For any success on 13406, compare against a separate SQLite exercise
   including multiple row shapes, several ways of projecting a query,
   and both direct and serialized forms. Test the actual instance methods
   in the pinned framework. Report mismatches and retain the original
   contract grade.

[Sydit](https://www.microsoft.com/en-us/research/wp-content/uploads/2016/02/sydit-pldi-2011.pdf)
derives transformations from sample edits. [Getafix](https://arxiv.org/abs/1902.06111)
learns repair patterns from historical fixes. [Semantic evolution](https://arxiv.org/abs/2604.02134)
uses models to work across candidate families. The narrow question here
is whether **a failed implementation can provide both sides of its own
example** and whether the execution split is useful beyond the static
match. Reusing expressions and learning from examples have long histories.
No claim of priority or general superiority follows from this trial.
