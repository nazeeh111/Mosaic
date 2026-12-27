# PHP follow-up on the remaining multi-state PHP episodes

These are the three PHP episodes with more than one applicable source
state in the September archive, using the same
[structural screen](CROSS_LANGUAGE.md). Each was reported unresolved.
The issue statements, counts of retained implementations, number of
compatible combinations, base source and one base-only smoke test were
available during design. Keep the submitted edits, original fix and
upstream test bodies out of probe design. Retain all three cases.

| Case | States | Extra trees | Behavior |
| --- | ---: | ---: | --- |
| Carbon 3005 | 3 | 12 | A computed interval survives serialization |
| PHP CS Fixer 7663 | 4 | 571 | Keep indentation for nested statements without braces |
| PHP CS Fixer 7875 | 2 | 3 | Keep the indentation of a multiline constant declaration |

* Freeze issue-only probes and additional comparison grids on the original
  checkout. Use the unmodified upstream implementation after its fix as
  the reference for the extra inputs. Verify each stage on the base and
  reference. Record missing dependencies and failed calibrations. Inspect
  every eligible change before executing it.
* Use the [Java and Ruby procedure](CROSS_LANGUAGE.md) with 12 proposals,
  seed 378, reduction within the cap, plus crossover and mutation, which
  found one of the two independent hits in the expanded Python study.
  Seal all choices before grading any proposed or submitted tree.
* Compare terminal-only selection, all snapshots, and each search.
  Only a candidate distinct from all recorded states and passing both
  stages over an entirely failed input pool counts as a new recovery.
  Repeat proposals after Git application. A second run with the same
  inputs can check reproducibility. Never add that to the case count.
* Enumerate the finite space after sealing. Require both contracts to
  accept a tree. Run the extra comparisons on all input states and
  nominations. During enumeration, skip the second stage on remaining
  trees that definitely fail the public checks. Retain all misses,
  indeterminate observations, per-method charges, original price and
  observed span. Timing of an archived trace has unknown endpoints.

This is local execution with PHP 8.6.1 via the command-line mode of
[FrankenPHP](https://github.com/php/frankenphp/releases/tag/v1.14.3).
The package under test is loaded from the pinned project checkout,
including the original tokenizer. The fixer PHARs provide external
dependencies. The Carbon setup loads only the dependencies needed for
the tested API. This setup has no claim to official grading.
