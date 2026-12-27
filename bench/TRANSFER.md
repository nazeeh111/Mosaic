# Prospective multi-file replay

This is a second, small transfer study, after inspecting all earlier results.
Freeze the search engine at the commit introducing this file. The four
following issues were chosen from path frequencies and counts of tests
associated with the issue. No terminal source changes, upstream test patch
or reference implementation for these issues was inspected for this design.
They are public, historically exposed issues on familiar projects. A
prospective analysis here is local to this experiment.

| Instance | Editable files under the package |
| --- | --- |
| django__django-14631 | forms/forms.py, forms/boundfield.py, forms/fields.py |
| django__django-12406 | forms/models.py, forms/widgets.py |
| sympy__sympy-14248 | printing/str.py, printing/pretty/pretty.py, printing/latex.py |
| sympy__sympy-16597 | core/assumptions.py, assumptions/ask.py, assumptions/handlers/ntheory.py |

Each had at least two associated tests, multiple archived failures touching
each of two package files, and appeared feasible with standard library
fixtures and the pinned compatibility setup. They were selected purposely
for this recovery opportunity. Retain every case even if it fails to
calibrate. Use the original 17 archives and historical eligibility rules.
Record any discrepancy between scope and the actual reference patch.

1. Write public probes using only the problem statement and the base API.
   Freeze them before looking at upstream test bodies or any candidate
   implementation. Keep the archive and source pins. No model inference
   during recovery.
2. Review the actual source changes before running any submitted code.
   Verify that the unchanged base fails the public contract and the
   distinct upstream checks. The upstream implementation must pass both.
   Record a failed control as a failed calibration and leave it in the
   denominator. Any later change to a probe is exploratory.
3. Use adaptive, paired, additive, greedy, whole, seeded random, frozen,
   repeated support and evolutionary crossover. Give each all admissible
   submissions and 12 additional distinct proposals, seed 378, deletion
   reduction inside the cap. Seal all methods before disclosing independent
   outcomes per issue. Run all eligible inputs against the gate. Repeat
   accepted repairs with Git in a fresh checkout. Record timeouts or
   infrastructure failures and make no negative claims from missing tests.
4. Count verified new solutions on the four assigned issues. Also report
   the subset where every eligible input failed, and the number of
   verified selections, false proposals, misses, evaluations, and time.
   Publish all method outcomes, without extending a budget after seeing
   a miss or replacing a case.

This study deliberately favors projects already set up on the machine.
It cannot estimate average deployment success. Independent checks measure
only the behavior exercised on pinned sources under a local runtime.

## Public checks

The first user message in each matching [September mini-SWE-agent
archive](https://github.com/SWE-bench/20260901_mini-v2.4.2_gemini-3-5-flash/tree/2f6637a2557da1f7b5f2b583ab7090a077bbeed2/trajs)
supplied the problem text. The statement digest covers the text following
the PR description header up to the closing tag. The probe was checked
against the base only. In table order above, the base passed 2/6, 3/5,
2/7 and 3/6 named behaviors. The search will use only these probes.

## Output handling amendment

One OpenHands submission for 14631 printed field comparisons to stdout.
The original JSON transport failed at that input, before finishing the
first search. The recovery engine, public checks, upstream tests and
verdicts remain frozen. The runner redirects output from loading and
exercising candidate code to stderr and reserves stdout for the structured
result. Rerun 14631 from a clean measurement directory, compare the
initial observations and report the aborted attempt separately. A change
in check behavior would invalidate the comparison.

## Package startup amendment

A circular forms import, a missing name during form construction and
other import-time failures can stop Python before the test runner builds
a suite. Both 14631 and 12406 reached their sealed submissions but the
original runner could not finish grading. After checking the affected
input diffs and exceptions, allow only the identified failure signatures
in the corresponding cases, and only when an editable source is on the
stack. Report them as build rejections with zero executed tests.
Unrecognized startup failures, grade infrastructure errors and timeouts
remain unscored. Report the number of build rejections. The revised grader
must also work on both controls. Its answers do not revise the selection.

Use the frozen code for each case, overlay the repaired oracle and
regate.py, and use a new evaluation directory. The replay must match the
sealed search transcript for all methods before any independent grade is
run. The recorded search costs remain those of the original computation.
