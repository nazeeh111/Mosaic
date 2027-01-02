# Can a failed fix keep its new behavior and recover what it broke?

[Patch-Conditioned Regression Recovery](https://arxiv.org/abs/2612.41320)
studies naturally occurring partial fixes. We used the
[pinned public artifact](https://huggingface.co/datasets/DataRepo/pcrr-artifact/tree/02373f547ed37afeec8b7ed6a6e2bc5c664b438d)
to ask a different question. Given **one** such production patch, its
base, and tests on which they disagree, can a local tool recover both
behaviors without another model call? Does a patch that does so still
pass the rest of the declared checks?

## What actually reproduced

The release contains 67 states on 43 issues. We checked the manifest,
contracts and all 67 patch hashes. We picked **all** Django and SymPy
issues because we already had native runners and dependencies for
those projects. The choice precedes local execution. The complete
selection is 22 issues, 35 submissions and 30 distinct production
versions. Six submissions on Django 13660 include four with identical
production bytes. Django 14672 has four submissions but only two
versions. Treat repeated versions as one assignment.

| Local observation | Submissions | Distinct versions |
| --- | ---: | ---: |
| Base misses target, patch passes it but regresses a prior check | 28 | 25 |
| Contract lists no prior checks | 4 | 2 |
| No prior check failed here | 2 | 2 |
| A target still failed here | 1 | 1 |

The [complete calibration](results/pcrr/controls.json) includes all
22 issues. No checks were skipped. Every projected module loaded.
The 25 opposing pairs cover 18 issues. Every pair has at least one
check in reserve. We ran 52 fresh Python processes, taking 1,029.51 s
elapsed with three workers, 2,820.23 s summed wall time and 157.60 s
of summed CPU time inside the invocations. The separate checkout
stage took 245.61 s elapsed. These timings exclude downloads and
environment setup. Agent generation costs are unknown.

This is a **development experiment**. The production diffs, original
control failures and test identities are visible during development.
We have previously worked on SymPy 17655. We read the test patch, base
revision, project identity, version and check lists from SWE-bench,
leaving out its repair column. No recovery outputs from the paper
enter search. These local measurements use native interpreters and
test adapters, production edits only and an explicit regression
signal. They cannot rank Mosaic against the paper's one-shot agents
or establish general correctness. A mismatch here says nothing
conclusive about membership under the canonical Docker harness.

## Decisions fixed before candidate search

* Take each distinct opposing pair independently. Do not share code,
  outcomes or policy updates across pairs. Coalesce only identical
  inputs to the same contract. Keep all originally selected issues
  in the report, including the exclusions above.
* Search sees the labels of the base's failures and the submission's
  regressions. Include all individual checks matching those labels.
  Reproduce **both** verdict vectors on this subset in fresh processes.
  Retain any mismatch as a failed calibration. All other declared tests
  are reserved. Keep each task's tests and dependencies fixed.
* Allow **eight distinct executable proposals** per method, including
  failed measurements. Stop at the first complete public pass. Exclude
  the two controls, replays of identical bytes and rejected syntax
  from the proposal count. Charge all process calls and planning,
  including extra profiling. Compare target-preserving reduction,
  seeded evolutionary search and Mosaic's existing adaptive search.
  Use seed 378, no post-pass reduction and the same syntax screen.
  Also measure a structural alternative and the contribution of using
  runtime observations. Record a miss even when there is no proposal.
* Publish each method's public decisions and tree and patch digests
  before testing **any** nominated repair on the reserve. Use the same
  gate for all arms. Apply the Git diff in a fresh reconstruction and
  run the complete contract from disk without a source overlay. Require
  matching file contents, a complete roster, no skips and two clean
  executions of passing repairs. Record rejections and partial results.
  Deduplicate identical measurements, charging each method the full
  logical cost. Report actual shared work separately.
* Use distinct production versions as the primary denominator, with
  per-issue and submission-level counts alongside. Check sensitivity
  to a smaller proposal budget and to control exclusions. No arm can
  call a model. Report CPU and wall time separately. Make no dollar
  savings claim.

## Rebuild calibration

Use the [native setup](README.md#reproduce) with a Python 3.11.15
interpreter in `MOSAIC_BENCH_PYTHON`, Python 3.9 in
`MOSAIC_LEGACY_PYTHON` and the [pinned dependencies](deps.json).
Use Python 3.11+ for the orchestration. A separate environment with
`duckdb==1.4.4` is needed only for `pcrr_sources`. None of the modules
below downloads an evaluator or runs a downloaded setup script.

```sh
root=work/pcrr/article
python3 -B -m bench.pcrr_inputs "$root/data" --fetch
python3 -B -m bench.pcrr_sources "$root" --fetch
python3 -B -m bench.pcrr_checkout "$root"
```

Review the code and test patches. Execute the next stage in a disposable
environment without credentials or network access. Python isolated mode
alone provides no sandbox. From the same working directory run

```sh
python3 -B -m bench.pcrr_run "$root" "$root/cal-a" --jobs 3
python3 -B -m bench.pcrr_controls "$root" --output "$root/controls.json"
```

Compare case IDs, tree hashes and verdict digests to the published
file. Timing varies. Reuse an output directory only for the same
environment. Provision a new directory for a fresh replay. The input
reader verifies LF-normalized SHA-256 hashes. Source and test pins
are in [pcrr-sources.json](pcrr-sources.json). The checkout stage
drops edits outside the production package, including edits to tests,
and records omitted chunks. For Django, labels map to individual
unittest IDs through SQLite-backed test discovery. For SymPy, the
adapter invokes the named functions in their test module. The
calibration and search load changed files through a source loader.
Only the separate gate tests the installed bytes on disk.
