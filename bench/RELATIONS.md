# Learning a missing relation from executable counterexamples

## Development protocol

The [earlier SymPy 20438 experiment](PROMOTION.md#results) stays at zero
accepted patches. It exposed a second problem. Two sets can contain
exactly the same elements and have different representations. The
historical implementation, the original base and the public nominees
all misclassified some strict comparisons. The original authors were
not assigned this broader task.

Use the **now exposed** 198 finite examples to test a different form
of reuse. A failed implementation may supply two correct directional
containment checks. Can their measured results predict equality and
both strict relations? The labels come from native Python sets and
tuples, independently of the SymPy values under test. The public
nominee `8ad9bbe8` supplies the two directions. The subject matter is
elementary. The experiment concerns the path from measurements to
programs, not discovery of new mathematics.

* Keep every observation. Project the two measured directions into
  a Boolean table, with expected equality and strict answers from
  the native relation. Abstain if a directional answer is unavailable
  or a pair of equal inputs requires different answers. If a row is
  missing, report exactly which inputs still lack evidence. Retain
  a smallest witness per row. Without additional assumptions about
  the function each of its four complete input rows is necessary.
* A missing argument represents either Boolean value. For a partial
  input, require an answer only when every completion agrees. Enumerate
  small expressions with the two arguments, constants, negation,
  conjunction and disjunction. Collapse programs with the same answers
  on all nine pairs of true, false and unknown. Keep the shortest by
  syntax node count, breaking ties deterministically. This finite
  calculation is separate from running a generated program.
* Use an explicit source adapter for this case. Retain the guarded
  conversion and subset override from the earlier three-role search.
  Replace structural strict comparisons on mixed products with the
  learned operations. Try a guarded equality fallback first, then
  promotion to an existing representation before the fallback, then
  a broader fallback for set operands. Preserve undecided symbolic
  comparisons without applying arithmetic simplification to sets.
  These choices follow inspection of the upstream failures and
  historical change.
* Compare against the single-provider alternative with the same
  adapter, direct two-valued logic, and versions omitting the strict
  change or symbolic guard. Keep the historical repair, the previous
  public nominees and the unchanged base as controls. Use the nine
  development checks and exposed examples of strict, empty, interval
  and symbolic comparisons to make a selection. Record every attempt
  and stop the primary policy at its first pass. Charge other variants
  separately. No model calls during generation, selection or replay.
* Freeze the public decisions and hashes before inspecting the extra
  checker. Repeat the selected implementations against the earlier
  tests and comparisons. Compare with the historical repair on a
  separate, independently authored panel. Retain regressions,
  executions that fail to answer and any compatibility limits. Check
  the broader upstream set tests where they can be calibrated.

A fresh agent wrote the extra panel from the unchanged base and the
public issue, without access to earlier candidates, results or upstream
changes. It reported deterministic output on the base and provided
only its invocation and SHA-256
`628b6f4a4e3a8dbdfa1a1a29dbe66227bc35ad9188f9a4a619b0ae6aa4cb2ba5`.
At this point we have checked the digest without opening the code or
outputs. This is an internal holdout. The development examples, the
five upstream methods and the previous 198 comparisons are all exposed.

A successful result would support this adapter on the tested inputs.
It would not show that the general harness can repair arbitrary relations
or outperform other coding systems.

## Public selection before opening the extra panel

The [record](results/relation-search.json.gz) selects **local**
(`b574135dc5`) on its first trial. Converted, general, single-provider
and ordinary two-valued logic also pass all thirteen development checks.
Dropping the strict change misses the strict check. Dropping the guard
raises an exception on the symbolic check. The three previous public
nominees pass nine each, the historical change eleven and the base three.
There is no distinction between the five public passes on this evidence.

The frozen selection digest is
`786a7330690f8d6c5ba7dd1b246a2bbce04fa85bddd688c747490905b04f8e08`.
Repeat the five passes on the five exposed upstream methods, the 198
exposed comparisons and the independent panel. Include the unchanged
base, historical change and three previous nominees as controls. Keep
the original selection even if an alternative wins. Run the broader
upstream set file on at least the base, historical change and local.
