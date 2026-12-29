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

## Results

**The selected patch passed all five upstream methods twice.** The [selection](https://github.com/nazeeh111/Mosaic/commit/7aff6590f4cc06c218c969d583a4ed17df7105a9)
was already public when we opened the additional panel. The two
strictness predicates test inclusion in one direction and the negation
of inclusion in the other. Equality requires inclusion both ways.
An unknown input stays unknown unless the other input determines
the answer. The formulas use three, four and four syntax nodes in the
declared grammar. The result depends on a human-written adapter
specific to this SymPy issue, including a guard for set simplification.

A separate reconstruction from 30 submission archives reproduced
each of the seven generated four-file trees and Git patch digests.
None of the 27 comparable submitted trees matched any generated tree
on those four files. Three archives could not supply all four files for
comparison. All 18 eligible original submissions had failed the five
upstream methods in the [previous study](PROMOTION.md#results).
The source adapter had access to the previous failures and historical
change. This is a second development experiment on a known issue.

### What the extra panel changed

The [independently authored checker](fixtures/relation_panel.py.in)
has the exact bytes committed to by digest before selection. It uses
Python tuples, immutable sets and rational numbers for the expected
relations. Its 682 observations include operator overloads, equality,
rewrites, intersections, other representations and nine controls.
Four questions depend on an unassigned integer. Neither fixed truth
value is justified. An unresolved answer on those four is appropriate,
and stays in the unresolved column. Observations overlap heavily.

| Implementation | Correct | Wrong | Unresolved | Exceptions |
| --- | ---: | ---: | ---: | ---: |
| Base | 274 | 48 | 309 | 51 |
| Historical repair | 532 | 92 | 58 | 0 |
| Earlier joint | 535 | 92 | 50 | 5 |
| Earlier single provider | 535 | 92 | 50 | 5 |
| Earlier greedy | 476 | 95 | 101 | 10 |
| **Local, selected** | **631** | **0** | **51** | **0** |
| Convert first | 631 | 0 | 51 | 0 |
| General fallback | 635 | 0 | 47 | 0 |
| Single provider | 631 | 0 | 51 | 0 |
| Ordinary two-valued logic | 627 | 4 | 51 | 0 |

The second trial of every new public pass reproduced the answer
table exactly. The general fallback answered four more questions.
The original selection stands. A **single provider tied it**.
There is no measured need for several agents in this result.
The two-valued comparison treated an unknown reverse inclusion as false
on four range or nested-product comparisons. Local abstained on all four.

Compared with the historical repair, local kept 526 correct outcomes,
corrected 88 wrong decisions, resolved 17 unknowns and abstained on
four previously wrong answers. It also **lost six correct decisions**.
Four were equality or simplified equality between a range-based
product and an equivalent explicit product. Two were strict comparisons
between a rectangle and a wider one. Of the 51 unresolved questions,
47 have concrete targets. A general fallback changes behavior for
unrelated sets. We have no guarantee about arbitrary symbolic inputs,
infinite products, or the resources required to expand large sets.

### Exposed examples and broader upstream file

All five new nominees answered the 2,376 exposed observations correctly
and passed nine explicit rewrites twice. They also passed the five
exposed upstream methods twice. Running every test function in the
updated upstream `sympy/sets/tests/test_sets.py` yielded 96 passes and
four declared expected failures for each nominee on both trials. The
historical repair had the same result. Base and each earlier nominee
had 94 passes, four expected failures and two other failures or errors.
The five mapped tests overlap the file. We used the source's own
expected-failure wrappers, without running the entire SymPy suite.

### Cost

The [public record](results/relation-search.json.gz) charges twelve
programs including all alternatives, controls and misses. Generating
the seven proposals together and executing the first chosen trial cost
42.56 elapsed and 2.77 CPU seconds given the earlier data and programs.
Development including preparation and setup took 476.17 elapsed and
32.64 CPU seconds. The selected-trial cost is included in this total.

| Grading stage, 15 trials each | Elapsed seconds | CPU seconds |
| --- | ---: | ---: |
| Five methods | 607.24 | 50.10 |
| Exposed comparisons | 643.18 | 44.44 |
| Extra panel | 623.23 | 47.52 |
| Broader test file | 1,972.88 | 99.65 |

The [60 grading trials](results/relation-grades.json.gz) plus setup
took 3,846.53 summed elapsed and 241.71 CPU seconds. The eight local
trials accounted for 546.26 elapsed and 32.43 CPU seconds excluding
shared setup. Two stages ran concurrently on a heavily loaded host.
The counts include checkout and testing. Earlier data collection,
[earlier search and evaluation](PROMOTION.md#results), human design,
checker authorship and independent source reconstruction are separate.
The reconstruction process took 212.79 elapsed and 6.02 CPU seconds.
The experiment used no model calls in generation, search or grading.
Original worker costs, total end-to-end latency and machine prices are
unknown. This is internal assessment without external replication.

### Reproduce

Check the frozen decisions, formula fit, returned values, labels,
repeated grades and costs from a clean checkout with the standard
library alone.

```sh
python3 -B -m bench.verify_relations
```

For source reconstruction, follow [the earlier input preparation](PROMOTION.md#reproduce).
Use `D` for the same prepared pool, `MOSAIC_BENCH_DATA` for the input
archive directory and `MOSAIC_BENCH_PYTHON` for Python 3.11.15 with
the pinned dependencies in the data directory. These are trusted-code
checks. Run them in your own isolation after source review.

```sh
python3 -B -m bench.rebuild_relations "$MOSAIC_BENCH_DATA" --out work/relations-review
P=$(mktemp -d)
G=$(mktemp -d)
python3 -B -m bench.relation_study prepare --pool "$D" --out "$P"
# Inspect all files under "$P/review" before execution.
python3 -B -m bench.relation_study measure --pool "$D" --out "$P"
for stage in upstream panel extra file
do
  python3 -B -m bench.relation_grade "$stage" --pool "$D" --review "$P/review" --out "$G" || exit 1
done
python3 -B -m bench.verify_relations --pack "$G" --file "$P/fresh.json.gz"
```

The grading driver uses the published selection, including the
original charges. Compare tree IDs, checks, labels and selected name
across runs. Fresh times and hence seals that include them will differ.
The file runner and extra observer require POSIX. The extra observer
limits each query to four wall seconds and the panel to forty CPU seconds.
