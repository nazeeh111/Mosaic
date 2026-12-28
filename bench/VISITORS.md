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
