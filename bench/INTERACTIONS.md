# When every submitted check is red

A migration can leave many interfaces half-changed. Neither keeping an
entire patch nor picking the most successful one helps if the base and
all attempts score zero. Can [complementary experiments](../docs/algorithm.md#when-no-attempt-improves-a-single-check)
discover compatible choices without a list of which tests exercise them?

## Protocol before the new trials

The [development example](../examples/migration.py) has 12 CSV fields,
24 edits and two failed patches. It reached its first passing program
after 20 proposals. Interrupting after eight and resuming with 16 more
produced the same 27 measured programs including the base, both inputs
and reduction trials. A separate CSV check enumerated every subset of
fields twice. The test maps and the intended answer in this demo are
known.

On development seeds 394001–394003 a first two-group design missed all
three three-group trials. A prototype tracking interacting requirements
reached 10 of 12 on 394001–394012. Abstract development inputs also used
395000–395011. The file-based method could beat the new design on local
changes. We used these findings to choose what to compare. Keep the
following groups separate.

* Draw from [nine library functions](learned_order_inputs.json) and
  [twelve more utilities](kernels.json). Each original and its eligible
  operator flips are known. Use the same public and reserved examples
  as previous work. Vary the changes, file order and assignment to
  checks. Each public test returns one bit for the conjunction of 48
  examples on every function in its group. Planners see numbered
  results. Only the mapped control receives the assignment.
* Local trials use 12 functions, each with one wrong token. A batch
  corrects the token but makes a different mistake in that function.
  Use seeds 398001 through 398012. Pair trials put 18 functions into
  nine groups of two. Triple trials use six groups of three. Each affected group
  exchanges a nonempty proper subset of wrong functions for the
  remaining ones. Use 399001–399012 and 400001–400012, respectively.
  On 401001–401004 withhold one necessary edit in the first triple.
* Give each of two scripted workers alternating groups. The other
  groups stay at the base. Verify the zero initial scores. These are
  constructed inputs with a known structure. Grouped outcomes hide
  component feedback that a developer able to change the tests could
  expose directly. Do not infer field prevalence or a live agent rate.
* Measure the planner used by `rescue`, its predecessor, earlier
  adaptive search, whole-program unions, evolution and paired effects.
  Also remove the wider rule learner, substitute random complementary
  rows, or remove propagation and the use of forced choices from the
  learner. The mapped control can enumerate the choices within each
  group in parallel and retain a local pass. It uses the earlier search
  if this fails. It has additional information.
* Run the [driver](interaction_study.py) with the same three initial
  evaluations and up to 24 further programs for each policy. Rerun all
  public examples for every request, even when another policy asked
  for the same bytes. Seed each policy with the trial number. Record
  first hits, all misses, CPU and elapsed time including planning.
  Keep input preparation, grading and search separate. No patch
  reduction or command-line startup is included in search time.
* Commit the public record before running the grade. Reconstruct all
  programs and replay all decisions. Compare the base, both submissions
  and each nomination with the original source and run 64 reserved
  examples per function twice. Report exact restoration and reserved
  agreement separately. Success in the primary comparison requires
  both, with no original submission passing. A reserved mismatch by a
  submission is necessary for the independent behavioral result. Keep
  all 40 trials in the report, even if this condition fails.

The source and input families overlap prior experiments. Fresh identifiers
test new arrangements within them. These tasks do not measure any model
provider's performance. Data acquisition, development and CPU time still
cost resources even though the scripts use no inference.

## Public decisions before reserved checks

[The frozen driver](https://github.com/nazeeh111/Mosaic/commit/ae9c905242500fd66dc6e0cf235e02df2c150ea2)
ran in a clean archive on Python 3.14.7. The [record](results/interactions-search.json.gz)
has canonical SHA-256 `5657b9f3301b8fcf34c6e1addd640381c1574341aad53b1f2441a1f814398166`.
It contains 400 decisions on 40 tasks. Rescue proposed 35 solutions, random
complementary trials proposed 33 and the method given the correct map
proposed 36. Removing the use of shared requirements left 24 nominations.
The earlier file-based planner proposed 12, all in the local group.
These counts precede independent checks. Every method missed the four
cases deliberately missing an edit.
