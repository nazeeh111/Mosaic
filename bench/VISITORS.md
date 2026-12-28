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
