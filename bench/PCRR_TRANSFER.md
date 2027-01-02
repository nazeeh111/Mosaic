# Does the result transfer to new projects?

This follow-up is separate from [the original two projects](PCRR.md).
That study exposed the submitted diffs and failures during development.
The result might reflect those examples, project selection or a weak
test contract. Here are the next checks, fixed after seeing the primary
results.

## Additional projects

Use every release entry for pytest, Sphinx and pylint. These are three
more Python projects with test-driven local workflows and no required
compiled library build. There are 11 submissions on eight issues. Four
lack prior checks in the released contracts. Keep all exclusions in
the denominator of an all-submissions sensitivity analysis. We have
seen the issue IDs, check labels and counts, and verified all 67 hashes.
The earlier archive analysis loaded per-state labels programmatically.
This is a prospective transfer check within a known benchmark, not an
independent blind sample.

1. Keep the [published algorithm](https://github.com/nazeeh111/Mosaic/tree/cd3ec5cec4b993c47ab3421b2828c0246f84320c)
   fixed. Reconstruct each pinned base, apply only the target project's
   production edits and the canonical test patch. An issue with no prior
   checks cannot establish a regression. Record any incompatible setup,
   missing test, changed skip or failure to reproduce the two opposing
   verdicts. Report any environment fixes.
2. Give each method only the checks on which the two controls differ.
   Require repeatable controls on that subset. Use the same eight-trial
   limit, seed 378 and physical gates as in the main study. Compare
   reduction, evolutionary and adaptive search, structure, the original
   context method and the revised exact-location method. Charge
   additional profiling. Do not use fixes or archived model outputs
   to propose code. Record every failure.
3. Publish all public nominees before checking the new programs on
   reserved cases. Any adjustment after new search observations is a
   separate development result. Do not pool results from the two cohorts.

## Are the four additional context wins robust?

The primary test gate does not answer this question. We will compare
all four extra nominations on Django 11095, 11490 (two versions)
and 13590 with their corresponding upstream repair. The following
families of probes were chosen **after** seeing the nominations and
before reading the reference patches.

* For 11095, compare inline selection on default and customized
  admin classes, with different request and object states. Report
  direct access to the extension method separately from the caller.
* For 11490, compare SQLite query combinations including union,
  intersection and difference. Vary selected columns, projection
  timing, and whether the operands use the same model.
* For 13590, vary the shape and nesting of sequences passed through
  lookup resolution. Include plain lists and tuples, named tuples
  and subclasses inheriting ordinary sequence construction.

Run probes on the original, the partial submission, the nominated
repair and the upstream version. Repeat them to check determinism.
Keep out-of-domain or inconclusive observations visible. Matching a
reference is a stronger check on these cases, not proof of correctness.
Reference outputs remain outside search. No later repair can replace
the primary score.

## Broader behavior results

**All four additional trace wins from the first study disagree with
the reference on some of these calls.** Passing all 712 original checks
across the nine nominations did not settle those behaviors. We use the
first study's frozen solutions throughout this table.

| Issue and observation | Calls returning a value in the reference | Differences in base | Differences in submission | Differences in nomination |
| --- | ---: | ---: | ---: | ---: |
| 11095 · default or custom inline getter | 162 | 108 | 108 | 108 |
| 11095 · construct inline instances | 162 | 88 | 108 | 54 |
| 11490 · same model | 467 | 0 | 192 | 192 |
| 11490 · different models | 459 | 0 | 228 | 117 |
| 13590 · plain and named sequences | 168 | 80 | 108 | 0 |
| 13590 · inherited sequence construction | 272 | 56 | 204 | 114 |

* The admin caller tolerated a missing method. An extending subclass
  could still fail when delegating to its parent.
* The two 11490 versions and their nominations differ in comments.
  Both gave the same counts, shown once. Choosing by model identity
  failed to preserve which projections the caller requested. This
  grid creates a new query for each comparison. It misses the original
  base failure, illustrating a second limit of these probes. The
  reference raised exceptions on 544 of 1,470 calls. The nominated
  patches differed on 376 of those too. They are recorded separately
  because success on an invalid input has no clear meaning.
* The sequence guard confused subtyping with a change to the constructor.
  For example, a tuple subclass with the ordinary tuple constructor
  can still require a single iterable.

[The original proposal choices](https://github.com/nazeeh111/Mosaic/commit/4c43b79d22d0df9fcaffd1ad6706aece13fee974)
preceded the [extra probes](https://github.com/nazeeh111/Mosaic/commit/a129a270832f36df0857325fc3b33b64c1e7f883).
Only after freezing these and completing the primary gate did the
comparison script extract reference implementations. Each program
ran twice. A preliminary run stopped when the base returned a generator
inside a one-field record. We changed the recorder to report the type
without consuming it and reran the entire grid with unchanged inputs.
The unsuccessful run took 510.60 s. The complete run took 494.58 s elapsed
and 98.06 CPU s for reconstruction and verification of 14 programs with
28 test processes. [Receipts](results/pcrr/behavior.json) include
per-group digests and exception counts.

To reproduce after the paired experiment, use the DuckDB environment
for the first line and the same native setup for the others.

```sh
python3 -B -m bench.pcrr_behavior "$root" --prepare
python3 -B -m bench.pcrr_behavior "$root" --directory behavior-2
python3 -B -m bench.pcrr_behavior "$root" --directory behavior-2 --replay
```

The second line executes additional code. Inspect the reference
patches first and keep using a disposable, offline environment.
Subsequent changes informed by these findings are **development
work**. They cannot turn this comparison into a held-out success.

## Six methods on the new projects

All seven submissions with prior checks produced opposing outcomes
on the complete suite and the search subset. Each is a different
production version. Only two of 42 searches nominated a patch.
Both chose the same tree for pytest 5692. The two trace methods
missed **all seven**. The [decision record](results/pcrr/transfer.json)
includes the four exclusions. Public search used 60 distinct calls
(195.19 CPU s, 2,413.91 summed wall s, 1,456.57 elapsed s with
two workers). Final controls cost another 77.16 CPU s and 664.39
elapsed s. There were two earlier setup attempts with 19 calls
including ten failed observations. These took 231.64 and 251.61
elapsed seconds. No reserve verdict for a proposed change was
used in these decisions.

### Reproduction

The host process ran on Python 3.14.7, with the DuckDB environment
from [the first study](PCRR.md) for input preparation. The following
commands assume the same pinned data, including the Lite and Verified
Parquet files. Use a Python 3.9.6 interpreter for the two additional
environments. We used uv 0.11.20 on Apple silicon.

```sh
root=work/pcrr/article
tx="$root/transfer"
python3 -B -m bench.pcrr_transfer "$root" --fetch
uv venv --no-project --python "$MOSAIC_LEGACY_PYTHON" "$tx/legacy"
uv venv --no-project --python "$MOSAIC_LEGACY_PYTHON" "$tx/apps"
uv pip install --python "$tx/legacy/bin/python" --no-deps --only-binary :all: --require-hashes -r bench/pcrr-lock/legacy.txt -r bench/pcrr-lock/atom.txt
uv pip install --python "$tx/apps/bin/python" --no-deps --only-binary :all: --require-hashes -r bench/pcrr-lock/apps.txt -r bench/pcrr-lock/checker.txt
```

Review the retrieved projects, test patches, dependencies and
production changes. Run the following in a disposable, offline
environment without credentials.

```sh
python3 -B -m bench.pcrr_observe "$root" "$tx/cal-3" --jobs 2
python3 -B -m bench.pcrr_transfer_search "$root" "$tx/cal-3" "$tx/search" --jobs 2
python3 -B -m bench.pcrr_transfer_search "$root" "$tx/cal-3" "$tx/search" --replay
python3 -B -m bench.pcrr_transfer_evidence seal "$root" "$tx/choices.json"
```

The [input inventory](pcrr-transfer.json) pins eight source archives.
The loader extracts only the Python implementations of wrapt and
lazy-object-proxy where no compatible wheels were available. One
submission uses a unified diff without Git headers. The reader
isolates the production file before application. Two setup problems
with historical pytest needed correction. We added atomicwrites and
the normally generated `_version.py` file with the advertised series
and a zero patch number. For parametrized test IDs truncated by the
benchmark at a space we ran **all** matching IDs after collection.
This expands 78 labels to 79 tests on 7432 and 80 labels to 81
tests on 7490. There were no skips in the final control runs.

The search runs the project's own pytest (versions 5.0–6.0) or
pytest 7.4.4 for Sphinx and pylint. Every query receives a disposable
copy of the project. The six methods use the original content,
structural and trace generators plus the v2 implementation of
`--preserve`. The last one measures the actual expression evaluation
point using temporary markers. None of the six uses upstream fix code
or an additional model call. A subsequent design informed by this
study has to be labeled as such.

### Transfer grades

The sole [sealed patch](https://github.com/nazeeh111/Mosaic/commit/88cd66fb438df6dc636f4f65de854d4da90d3516)
passed **70 checks twice**, including 67 reserved checks. Both runs
started in fresh copies with the Git patch applied physically. The
same pytest adapter checked the full suite. This differs from the
standalone judge for the first two projects. The two grade runs
together took 216.21 s elapsed including verification of the inputs.

| Method | Accepted / 7 | Misses | Public trials | Profiles | Charged calls | CPU s | Wall s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Reduction | 1 | 6 | 13 | 0 | 29 | 102.2 | 1,297 |
| Evolution | 1 | 6 | 16 | 0 | 32 | 118.6 | 1,465 |
| Adaptive | 0 | 7 | 22 | 0 | 36 | 119.4 | 1,435 |
| Structure | 0 | 7 | 12 | 0 | 26 | 90.5 | 1,095 |
| Statement trace | 0 | 7 | 12 | 6 | 32 | 111.6 | 1,345 |
| Expression trace | 0 | 7 | 12 | 5 | 31 | 111.1 | 1,357 |

[Costs](results/pcrr/transfer-grades.json) include planning and
any grade for the method, with controls and environment setup
reported separately. All 11 submissions are distinct, with four
unevaluable for regression. Including them gives 1/11 submissions
and 1/8 issues for each winning method. The previously promising
trace advantage did not transfer to this small cohort.

For the complete run use the code at the sealed revision above.
After sealing the search, run

```sh
python3 -B -m bench.pcrr_transfer_evidence grade "$root" "$tx/grades.json"
python3 -B -m bench.pcrr_transfer_evidence replay "$root" "$tx/grades.json"
```

The next development pass will consider a simpler alternative first
when the last modified block can be rolled back intact. For the three
failed broader behavior checks, it will also test missing default
implementations, a local copy before mutation and whether a subclass
inherits a built-in constructor. This is **post hoc**. The reference
implementations and earlier results were visible when choosing these
hypotheses. We will keep those results separate.
