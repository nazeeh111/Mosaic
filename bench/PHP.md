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

## Running the study

Use a fresh working directory in a disposable environment. The first
command checks the pinned public archives without executing agent code.
Review the source changes and dependencies before running the remaining
commands. Use the CLI specified in [the lock](php-input.json), or set
`MOSAIC_PHP` to the absolute path of a PHP CLI with Phar and tokenizer.
Changes of runtime are separate experiments.

```sh
python3 -B -m bench.cross_language fetch --php
python3 -B -m bench.cross_language run --php
python3 -B -m bench.cross_language evidence --php
```

The [runner](php_runtime.py) constructs a clean source tree using
SHA-256-pinned archives. Only the Carbon reference checkout receives the
other PHP changes from the same upstream patch. Every candidate starts
from the base dependencies. A reflection check ensures the specified
class and project helpers actually load. The harness compares return
values. It records incidental standard output from an archived debug
edit separately. A public rejection can skip further comparisons during
enumeration. Only an explicit failure counts as negative evidence.
The machine-readable report is in `work/sept2/php/comparison.json`.

### Setup correction before any search

The [first launch](results/php-setup.json) stopped at the project loader
on all three references. PHP returned canonical paths under `/private/var`
and Python passed the temporary directory through its `/var` alias.
The initial base-only smoke test used a path without that alias.
Canonicalize the temporary directory before comparing source paths.
Keep the loader check and all return-value checks unchanged. Use
a fresh destination with `--root work/sept2/php-second` on both the run
and evidence commands when retaining the original setup receipts.

Carbon calibrated after this correction. The cost summary then read the
last nomination repeat in place of the reference repeat. This raised a
missing CPU-time error after all decisions, confirmations and enumeration.
Keep the original sealed choices, two patch digests and known cost. The
time for those first two confirmation calls is unavailable. The correction
changes only accounting. Run the entire study in a fresh directory and
compare the new choices and bytes to the retained first run.
