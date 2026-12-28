# Can a partial fix be in the wrong method?

## Scope and hypothesis before evaluating generated patches

SymPy 14248 was an unsuccessful [transfer case](TRANSFER.md).
All ten archived programs failed the independent gate. The public
suite has seven checks spanning string, pretty and LaTeX renderings of
matrix expressions. The closest program passed three. Earlier search
methods never solved the issue. We examined the original inputs, failure
reports, specialized and general printer implementations, public output
and changed upstream tests. This experiment is development on an exposed
issue. Its outcome cannot change the original result.

Several agents changed the general sum or product handlers. A specialized
visitor can bypass those changes. One submission handles the leading
element of a product **inside a sum** and constructs a new product from
the remaining elements. A different submission has a loop that combines
rendered terms while respecting an existing leading sign. The unmodified
program already has several ways to combine results. These are hints about
different stages of the same operation.

Test whether we can extract a rule from the first attempt and move it to
the visitor for the corresponding child type. Combine it with the other
attempt's reducer wherever its local names and parameter shape fit.
For non-string output, try the original element transformation with a
reduction used elsewhere in the same class and suggested by a failed
attempt. Transform Python syntax only, using the base and attempted
implementations as inputs. Keep the generator free of issue IDs, project
names, evaluation outputs, method-specific identifiers and literal tokens
identifying the expected result. No model calls during search.

### Controls

* Use the same base, writable files and original patches. Retain the first
  nominated output even if it fails. Spend at most twelve novel public
  queries using this rule. Report every additional diagnostic separately.
* Compare child changes alone, parent changes alone, whole fragment
  combinations, plain delegation to the more general sibling and removal
  of each contributing input. Measure which files and methods mattered.
  Prior adaptive, paired, crossover, compatible union and consensus
  scores come from the same input pool and twelve-proposal budget.
* Reapply the result using Git in a fresh checkout for the twelve mapped
  upstream tests. Require a second fresh success. Report any mismatches.
  Check each contributing attempt on its own. Run a separate comparison
  of grouping, signs, coefficients, products and noisy inputs. Preserve
  any counterexamples even after public and mapped tests pass.
* Charge public and independent calls, historical controls, generation,
  elapsed wall time and child CPU separately. No reliable price is
  available for the original ten inputs. Do not count selection of a
  single passing original as a successful reconstruction.
* Check reach outside this known case by scanning the existing fourteen
  historic pools for structural matches. Record abstentions. The narrow
  experiment belongs outside the default planner unless justified by
  evidence of useful transfer.
## Stronger check after first selection

The first selected candidate (`439951d7`) passed seven public checks.
It failed one of twelve upstream tests. The normalizer in the public
test ignored spaces. The pretty printer's reducer suppresses the whole
separator before an already negative term. Two consecutive negative
products need a space between them. All the mapped assertions, including
this failure, are now development inputs. The earlier extraction missed
one wrapper for a structured token. The four-change candidate from that
version is retained as a withdrawal in the first experiment.

Try one further repair. For a structured reducer, look in the class
for a constructor placing a token before an object and returning a
tagged value. Derive the padding from the original delimiter. Add only
the leading padding when a noninitial value carries the corresponding
tag. Retain the candidate selected earlier and its failed verdict. Charge
that first selection and the new one separately. Check the withdrawal of
each change. Include a simple alternative which replaces each specialized
visitor with a direct call to a less specific sibling.

### Additional validation before executing the revision

Build 96 expressions from six templates, four signed coefficients and
four contexts. Include left and right grouping and noncommuting matrix
products. Print plain text, ASCII pretty, Unicode pretty and LaTeX.
Reconstruct products and sums from the characters using a small independent
parser. Compare the result against ordered monomials computed directly
from the input templates. Count unsupported syntax and disagreements as
failures. Report remaining explicit unit factors and adjacent conflicting
signs as separate style defects. Compare exact output against the historical
reference separately. A difference need not be a semantic error.

Test the base, the two contributing submissions, both generated candidates
and the historical implementation. Repeat the revised candidate and the
reference. Also check the original files' three broader printer test
modules, recording missing requirements, unstable controls and exclusions.
Keep all outcomes. No hidden model calls, hand-edited answer patches or
claims about issues that did not activate the rule.
## One last development trial after comparing all four formats

The spacing retry passed all twelve original checks twice and preserved
the value of every expression in the 384-output grid. Ten pretty forms
still contained adjacent plus and minus signs. All occurred with a
negative coefficient other than minus one. There were 34 exact differences
from the historical output, including 24 extra parentheses in strings.
Keep the previous results. The grid is now development feedback.

Complete two omitted cases in the same transfer. Use the second numeric
guard in the failed parent, with its coefficient, separator and type
import, at the analogous child visitor. For a structured part, try the
second donor's textual prefix test alongside the base's negative tag.
Record both changes separately and together. Do not select on the basis
of a wider check's results.

Check the nominated combination on a new set of signed products,
including sums on both sides, noncommuting order and coefficients
from minus seven to seven. Use distinct single-letter matrix names so
that evaluation does not introduce powers. Test plain, ASCII pretty,
Unicode pretty and LaTeX forms. Check polynomial meaning independently
and compare exact agreement with the reference. Retain unsupported and
noncanonical outputs. Also check plain and nested matrix indexing.
These tests exercise the mechanisms we chose, not general symbolic
printer correctness. The original test failures and all subsequent
development costs count.

Four wider tests failed on the unmodified program with a Python syntax
tree error. The compatibility follow-up may translate the historical
parser's representation of the Boolean literal False only in those
four tests, after observing the same error in an unmodified execution.
Keep compatibility results separate from native outcomes.

## A wider test of simpler alternatives

After the visitor trials, a static count on the same ten SymPy submissions
found 35 new clean Git merges, 255 new combinations of repeated token
edits and one new combination of repeated line edits. Deduplicating
across methods leaves 290 programs. Run the [existing comparison](BOUNDS.md)
on all 290. Give each program the full twelve upstream tests. Confirm
any pass in a fresh checkout. A program that does not build counts as a
failed build. An unexplained runner error stays unknown. These methods
receive more chances and more test information than the original search.
This is a retrospective availability comparison, with no claim of
reproducing another paper's system.

Run `python3 -B -m bench.bounds --transfer 14248` using the pinned inputs
and the same environment. Review the historical patches first and use an
isolated environment. The trial starts from the four-case study's pool.

## Results on SymPy 14248

Two unsuccessful submissions had complementary information. An
Agentless patch recognized when a product starts with a negative unit
but tried to handle it while adding terms. A MarsCode patch separated
the sign from an already printed term. The generator moved the product
rule to a specialized child visitor. It reused the sign-aware loop for
both text formats. The structured output used a reducer suggested by
one submission in a calling convention already present in the base.

The final Git patch (`65d48d61`) differs from every input and from the
upstream implementation. Its three candidate selections and every
intervention used zero model calls at execution time. **The operator was
developed after looking at the task.** Two later revisions used diagnostic
feedback. This experiment demonstrates a reconstruction mechanism, not
an autonomous discovery on a fresh issue. It remains an experiment
outside the default CLI. None of the other thirteen archived issue pools
activated the initial rule.

### Validation

| Version | Seven public checks | Twelve mapped tests | Differences / 384 | Differences / 744 |
| --- | ---: | ---: | ---: | ---: |
| Base | 2 | 1 | 214 | 548 |
| Child rule alone | 4 | 9 | — | — |
| Parent rules alone | 3 | 1 | — | — |
| First selection | 7 | 11 | 86 | — |
| Spacing retry | 7 | 12 twice | 34 | 168 |
| Numeric branch only, added to retry | 7 | 12 twice | 10 | — |
| Prefix test only, added to retry | 7 | 12 twice | 24 | — |
| Combined revision | 7 | 12 twice | 0 twice | 0 twice |

Differences compare exact output to the historical repair. A dash means
the version did not run that grid. The first grid contains 96 expressions
in four formats. The second contains 720 renderings of signed products
and 24 matrix indexing outputs. An independent parser recovered the
expected ordered products for all 1,104 expression outputs of the final
revision. The indexing checks compare output only. The original base
also preserved the polynomial meaning of the 1,104 expressions. This
is a formatting defect. For instance, the first spacing retry sometimes
printed `-D + -3*A*B`, while the reference printed `-D -3*A*B`.

Removing any one of the five operations lost at least one public check
and failed the mapped suite, both on the initial selection and the spacing
retry. Omitting either contributing input and rerunning extraction caused
abstention. This is necessity within that recipe. A different rule could
still succeed. Delegating to the related general handlers triggered
recursion on all seven public checks. The [original nine methods](TRANSFER.md)
all failed on this pool under their earlier twelve-proposal budgets.

In the three full printer test modules, the final patch and reference
both passed 309 tests twice. Three tests marked as expected failures
were excluded. Four raised `ValueError` on the base, reference and
final program. Python 3.9 rejected the old parser's construction of the
Boolean literal `False` as an identifier. A [separate adapter](visitor_compat.py)
reproduced the error first, changed only that syntax node in memory and
then passed the four tests on both the reference and final patch, twice.
The native result remains **309 passes, four errors and three exclusions**.

### Charges

| Recorded work | Executions | Wall seconds | Child CPU seconds |
| --- | ---: | ---: | ---: |
| Base and input probes and gates, reused from original study | 22 | 1,401.5 | 68.6 |
| Three selected candidates and their checks, subset of next row | 8 | 311.7 | 24.0 |
| All selections, probes, withdrawals, controls and gate repeats | 40 | 1,342.2 | 110.3 |
| First rendering grid | 12 | 463.7 | 29.5 |
| Wider rendering grid | 6 | 447.6 | 22.8 |
| Broader module checks | 10 | 1,219.7 | 60.7 |
| Four-test compatibility check | 6 | 361.4 | 20.0 |

The 40 observations cover 18 trees, including the base. They used
1,539.3 seconds including checkout preparation. Fourteen distinct new
diagnostics in addition to the three selections tested rival explanations.
A reused tree counts once per stage. Setup and generation took another
35.1 and 91.3 wall seconds. The separate 14-issue scan took 133.9 seconds.
One interrupted process resumed from complete observations. Time lost
to the interruption is unknown. Timings include substantial host
scheduling delays. Prices of the archived submissions and total elapsed
time for the original workers are unknown. This comparison cannot rank
live harnesses by cost or speed.

### All 290 static alternatives

The [complete comparison](results/visitor-bounds.json.gz) started with
the same base and ten failed submissions. It used the implementation
at `c128c6b` and Git 2.54.0 (Apple Git-157). Of 90 ordered pairs, 70
merged cleanly, leaving 35 new distinct trees. Eight recurring token
edits yielded 255 more. The only new recurrent line combination was
also in the token set.

| Method | New programs | Build failures | Ran all twelve | Passed | Test wall s | Child CPU s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Git pairs | 35 | 6 | 29 | 0 | 2,106.1 | 107.0 |
| Repeated tokens | 255 | 240 | 15 | 0 | 2,237.8 | 126.2 |
| Repeated lines, included above | 1 | 0 | 1 | 0 | 54.7 | 3.1 |
| Distinct union | 290 | 246 | 44 | 0 | 4,343.9 | 233.2 |

The base failed eleven tests. The historical repair passed all twelve.
Together the controls cost another 132.2 wall seconds and 6.9 CPU
seconds. Generation took 31.2 wall seconds across the three methods.
Every executable proposal had at least two failed assertions. Seven
also raised exceptions. On fresh Git checkouts those seven repeated
the same failed and errored tests, with thirteen `TypeError` exceptions
in total. The extra diagnostics took 75.3 seconds of preparation and
548.0 seconds of testing (24.3 child CPU seconds). The diagnostic runner
adds exception class names to the oracle's output. It leaves its
assertions, exit conditions and original scores intact.

The combined visitor program did not occur in any static set. This
rules out these particular compositions on **this exposed task**.
The static methods received the full gate for every buildable program.
The visitor operator benefited from development on the issue. Neither
comparison estimates performance on new tasks. The high number of
build failures is a reason to screen syntax before spending test time.

## Reproduce

The [compressed observations](results/visitors.json.gz) contain all 94
records, including program identities, every rendering, named outcomes
and timings. The offline checker imports neither Mosaic nor SymPy.
From the repository root run

```sh
python3 -B -m bench.verify_visitors
python3 -B -m bench.visitor_bounds
python3 -B -m unittest discover -s tests -p test_visitors.py -v
```

For fresh trials use the [historical preparation](README.md#reproduce)
and inspect all ten archived patches and the pinned test changes.
The generator used CPython 3.14.7. The tested checkout used Python 3.9.6
at `MOSAIC_LEGACY_PYTHON`. Review each generated patch before execution.
Use a disposable, credential-free environment. With one absolute data
directory, the stages are

```sh
python3 -B -m bench.visitor_study scan
python3 -B -m bench.visitor_study prepare
python3 -B -m bench.visitor_study public
python3 -B -m bench.visitor_study gate
python3 -B -m bench.visitor_retry prepare
python3 -B -m bench.visitor_retry run
python3 -B -m bench.visitor_finish prepare
python3 -B -m bench.visitor_finish run
for mode in grid wide modules compat
do
  python3 -B -m bench.visitor_check "$mode" --finish
done
python3 -B -m bench.verify_visitors --pack "$MOSAIC_BENCH_DATA/visitor/trial" --file work/my-replay.json.gz
```

The generator reads the source, never evaluation outputs as replacement
code. The retry checks the earlier rejection. Selection and comparison
scripts run separately. The historical discovery observed the initial
grid before developing the numeric case. The commands above reproduce
the frozen proposals, not that chronology.

For the static comparison, run the command in the earlier
[comparison plan](#a-wider-test-of-simpler-alternatives) with a fresh
data directory prepared for the transfer study. Use the frozen generator
at `c128c6b`. To repeat the seven diagnostics and archive the comparison
using the current tools, run

```sh
python3 -B -m bench.visitor_bounds --repeat-errors "$MOSAIC_BENCH_DATA/bounds-transfer"
python3 -B -m bench.visitor_bounds --pack "$MOSAIC_BENCH_DATA/bounds-transfer" --file work/my-bounds.json.gz
```
