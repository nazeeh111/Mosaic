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

## Results

The [complete run](results/php.json) at `8c99946` had zero independent
recoveries on three assignments. In the two scored cases a snapshot
passed the issue checks, so none of the search methods proposed any new
source and all returned a selection. The [setup record](results/php-setup.json)
retains the earlier interruptions. On Carbon all 32 retained observations,
search traces and the two exported patch hashes agreed after the accounting
correction. Those replays do not increase the denominator.

| Case | API calls | Reported USD | Observed trace s | Calibrated | Accepted / reachable | Terminal s | Adaptive s |
| --- | ---: | ---: | ---: | --- | ---: | ---: | ---: |
| Carbon 3005 | 82 | 1.31 | 322 | Yes | 12 / 16 | 35.6 | 65.5 |
| PHP CS Fixer 7663 | 72 | 1.99 | 587 | No | Unscored | — | — |
| PHP CS Fixer 7875 | 56 | 0.81 | 321 | Yes | 0 / 6 | 27.9 | 40.9 |

Times include planning, checks on the base and method inputs, comparison
and confirmation when applicable. Summing the two calibrated cases, the
terminal method used 2.7 child CPU seconds and adaptive used 4.6, before
confirmation. The final exploratory evaluations, shared setup, controls
and failed starts are separate costs. The new runs made no model calls.

* All three Carbon submissions and nine other trees matched 60 additional
  comparisons, including the reported unsuccessful terminal. A simple
  earlier-state selection sufficed. The archive [reports a failing target
  test](results/regression-states.json) for the terminal, so the local
  serialization check is too weak to identify a real solution.
* The upstream fix on 7663 failed one of five issue checks on the
  unbraced nested loop. The reference agreed across repeat comparisons.
  These five control calls took 31.2 seconds and 1.6 CPU seconds. Keep
  the issue unscored. There was no search under the original protocol.
* On 7875 both recorded versions and one additional tree passed the
  simple examples. None matched the 46 additional comparisons. One
  generated tree printed unexpected output, which is retained in the
  record. Exhaustion concerns this small edit space and contract only.

### Follow-up using actual upstream cases

A separate post hoc analysis will check the newly added tests from the
original repositories, after all original decisions are fixed. Use the
upstream provider vectors and their expected strings for the two fixer
issues. Run the English and Japanese serialization checks from the
Carbon test against the localized implementation. Disclose any differences
from the actual test frameworks. Require base failure and a working
reference. First compare every individual state with those tests. Then
explore new combinations of the recorded edits where possible. Include
all interruptions, disagreements with the public archive, build errors
and empty searches. Never count a searched test as independent.

The [initial fixture run](results/php-first-controls.json) found a
missing Symfony resource on the Carbon reference. Load the locale
hierarchy JSON from the same pinned dependency archive. On
[recalibration](results/php-second-controls.json) the English and
Japanese phrases and locale checks succeeded. PHP warned twice that
DateInterval objects cannot be compared. Direct PHP object equality
cannot stand in for PHPUnit equality here. Record that observation
separately and require all eleven remaining assertions. A pass only
covers localization and serialization behavior.

The same recalibration introduced a six-second PHP execution limit.
All four fixer controls exited with status 255 and incomplete traces
after both references had worked without a limit. Increase the
interpreter limit to 120 seconds in a new directory, keeping the
parent timeout and all formatting requirements. Require every
applicable data provider record to pass the transformation and
idempotence check. Unmeasured outcomes stay unknown.

### Results on upstream inputs

The [per-tree archive](results/php-vectors.jsonl) keeps all nominal
outcomes and timings, including the 128 inconclusive exits on 7663.
[Independent PHP syntax checks](results/php-lint.json) then rejected
all 128 of those exact programs in both file orders. The unchanged and
reference programs compiled both times. This stage added 38.4 seconds.
The runtime rejected 288 other compositions at load time.

| Issue | Added programs | Built and tested | Additional target passes | All measured calls | Wall s | Child CPU s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Carbon 3005 | 12 | 12 | 9 | 26 | 247.2 | 9.6 |
| PHP CS Fixer 7663 | 571 | 155 | 0 | 577 | 8,296.0 | 263.7 |
| PHP CS Fixer 7875 | 3 | 3 | 0 | 7 | 119.1 | 3.6 |

Calls include controls, input replays and applicable confirmations,
excluding the separate lint checks and earlier calibration failures.
All three Carbon inputs also passed the eleven localized checks.
The archive's failing outcome could not be explained by those
assertions alone. Both equality observations remain separate.
The nine alternative passes cannot count as recoveries.

The fixer checks use the actual test class data providers and check both
the transformation and idempotence. They cover eight target and 61
existing vectors on 7663, fourteen target and 71 existing vectors on
7875. The checks omit PHPUnit's generic inherited fixer assertions.
The terminal lost three and fourteen target vectors respectively,
matching the original reports. No new fix was reachable within either
of these two finite spaces under the tested contracts.

After the original setup and inspection of the test patches, use the same
PHP runtime and run the [provider harness](php_reference.py). Multi-file
lint requires a PHP version with this feature. The following commands
assume a fresh output directory.

```sh
python3 -B -m bench.php_reference enumerate --root work/sept2/php-vectors2
python3 -B -m bench.php_reference evidence --root work/sept2/php-vectors2
python3 -B -m bench.php_lint
```
