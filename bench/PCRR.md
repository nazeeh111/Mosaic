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

## Public search decisions

The [nomination record](results/pcrr/decisions.json) covers all 125
method and input pairs. Every restricted control agreed with the
full run. There are 15 distinct patches to grade. A public pass alone
does not qualify as recovery.

| Method | Nominees at 1 / 2 / 4 / 8 trials | No trial | New trials | Unknown | Profiles | Calls |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Target-preserving reduction | 0 / 1 / 4 / 4 | 11 | 44 | 0 | 0 | 94 |
| Evolutionary search | 1 / 1 / 1 / 2 | 11 | 63 | 1 | 0 | 113 |
| Adaptive search | 1 / 3 / 3 / 4 | 11 | 51 | 0 | 0 | 101 |
| Structural changes | 3 / 4 / 4 / 5 | 13 | 30 | 2 | 0 | 80 |
| Structural changes with context | 7 / 8 / 8 / 9 | 9 | 35 | 2 | 18 | 103 |

A method pays for its two public inputs on every assignment. A
profile costs an additional call but does not use a candidate slot.
On Django 11490, reduction of the version with a comment can produce
the other worker's program. Both assignments requested exactly the
same bytes and tests. The cache serves that observation twice with a
different role. Each search sees only the queries it chose. Physical
execution used 190 distinct calls, 5,169.88 summed wall seconds and
370.52 CPU seconds inside the invocations.

The static arm tries removing repeated context at an edit boundary
or a newly added fallback clause, then transplants individual
expressions, statement blocks and lexical scopes in either direction.
It filters duplicate syntax trees. The context arm starts with the
same two inexpensive operations. If needed, one trace of the
submitted version records joint predicate values where the programs
differ. A proposed intervention must change at least one observed
context in each regressing test and none in the passing tests.
Static transplants remain available afterwards. A new branch can
still be wrong on unseen inputs.

This builds on [regression repair across versions](https://www.comp.nus.edu.sg/~abhik/pdf/ICSE15-relifix.pdf),
[conditional synthesis](https://arxiv.org/abs/1811.04211),
[test-equivalent patch classes](https://arxiv.org/abs/1707.03139)
and [testing under preservation conditions](https://darkrsw.net/papers/TOSEM2023.pdf).
The specific experiment tests a small combination of these ideas.
For any failure whose observed contexts are all shared with successes,
Mosaic also looks for a small set of passing tests witnessing that
obstacle. This argument assumes one fixed choice per observed context
and uses only defined predicate columns. It cannot rule out a change
to the operation itself or a different observation vocabulary.

### Reproduce and replay

From the calibrated directory above, run each stage in sequence.

```sh
for method in search structure cuts
do
    python3 -B -m "bench.pcrr_$method" "$root" "$root/search" --jobs 2
done
python3 -B -m bench.pcrr_decisions "$root" "$root/decisions.json"
```

Append `--replay` to each search command to require local observations
for every decision. The receipt checker reopens each nominated patch,
applies it with Git, recomputes its tree hash and accounts for every
observation including failures. Compare per-method tree and patch
hashes across machines. Cache identities and timings depend on the
local environment. The reported benchmark uses the library generators
with a separate native adapter. Its trial budget counts unknown
observations and allows search to continue after a failed subprocess.
The interactive command is more conservative on a checker error.

We will also look for independently authored tests in
[UTBoost](https://github.com/uiuc-kang-lab/UTBoost) for **every**
nominated issue after publication. Where runnable, this is a separate
stress test. No additional test result will change the original nominees
or be substituted for the primary gate.

## Independent execution of the sealed patches

**Nine of 25 distinct versions passed the full declared test contract
twice with context.** They cover eight of 18 issues. Sixteen versions
remain unsolved. The [standalone judge](pcrr_disk.py) imports neither
Mosaic nor the search adapter. It loads actual files, checks module
origins and requires one complete result per ID. The
[driver](pcrr_gate.py) rebuilds from the pinned archive, applies the
test patch and the exact Git diff and verifies the files before and
after each run. All 43 control programs reproduced their full verdict
vectors. Fourteen of 15 distinct nominations passed the judge twice.
One evolutionary proposal on Django 11583 failed the reserved
`test_snapshot_files_with_duplicates` check.

| Method | Accepted / 25 | Issues / 18 | No nomination | Rejected | Calls | Total CPU s | Summed wall s | Median wall s per assignment |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Target-preserving reduction | 4 | 3 | 21 | 0 | 102 | 230.3 | 3,065 | 79 |
| Evolutionary search | 1 | 1 | 23 | 1 | 116 | 237.0 | 3,292 | 86 |
| Adaptive search | 4 | 3 | 21 | 0 | 109 | 243.8 | 3,228 | 86 |
| Structural changes | 5 | 5 | 20 | 0 | 90 | 237.9 | 3,290 | 60 |
| Structural changes with context | 9 | 8 | 16 | 0 | 121 | 343.6 | 4,662 | 174 |

Each row charges planning, public control calls, all requested trials,
profiling and fresh checkouts for judging nominees, including repeats.
Sharing a call reduces physical work only. The median sums the same
charges per assignment. Wall times reflect parallel work on a loaded
machine. These are measured costs for this run, with no guarantee of
latency on another machine. The context method used 38.2 CPU seconds
per accepted version including misses. The corresponding figures
were 47.6 for structure and 57.6 for reduction. The context method
required **more total work**. This is an equal proposal limit, not
an equal time comparison.

Shared costs are separate. Besides initial calibration, physical
grading took 1,938.00 s elapsed with three workers. The 43 disk
controls cost 270.82 CPU s and the 29 nomination runs cost 191.40
CPU s, including checkout creation and cleanup. The original agents'
costs, provisioning and end-to-end dollar price remain unknown.
No search or judge here calls a model.

* With one **candidate** each, the respective counts after grading
  are 0, 0, 1, 3 and 7. With two candidates they are 1, 0, 3, 4 and 8.
  Profiles still cost a process. Version-level and aliased submission
  counts coincide on accepted repairs in this sample. Counting all
  exclusions as unrecovered gives 9/30 distinct versions, 9/35
  submissions and 8/22 issues for the context method.
* The nine nominations account for 712 executed test IDs per round,
  including 596 reserved during search. Two assignments use the same
  Django 11490 contract. Those counts include repeats across
  assignments. The four additional successes over structure came
  from Django 11095, 11490 (two submissions) and 13590. All five
  structural successes survived. Both reduction and adaptive search
  recovered a different Django 17087 version that the new method missed.
* The search selected one procedure before seeing a grade. These
  versions are correlated within issues and represent only two
  repositories. The extra successes over the static ablation represent
  just **three** issues. Treat the differences as descriptive. This
  experiment establishes test results, with no claim of general
  superiority or agreement with the maintainers on other inputs.

### Check the figures

```sh
# Recount the published decisions and grades without downloading a project.
python3 -B -m bench.pcrr_report

# Rebuild all physical measurements after reproducing the search.
python3 -B -m bench.pcrr_gate "$root" "$root/disk-a" --jobs 3
python3 -B -m bench.pcrr_report "$root" --output "$root/grades.json"
```

The [per-program receipts](results/pcrr/grades.json) include failed
checks as counts and verdict digests. Recounting checks consistency
only. Use the second pair of commands for independent execution.
Use the [sealed search revision](https://github.com/nazeeh111/Mosaic/tree/4c43b79d22d0df9fcaffd1ad6706aece13fee974)
for the original generators if search implementation changes.
The subsequent CLI observes exact operand evaluation points and
can challenge a second condition. The table refers to the frozen
statement-entry version.

### What did the published agents do on overlapping inputs?

The [raw release](https://huggingface.co/datasets/DataRepo/pcrr-artifact/tree/02373f547ed37afeec8b7ed6a6e2bc5c664b438d/results)
contains per-state labels for two prompting conditions. Our
[archive reader](pcrr_archive.py) matches IDs and checks patch hashes
where the table provides them. It counted the following `SUCCESS`
labels, with generic prompting first and preservation prompting second.

| Archive table | 67 states | 35 selected | 28 reproduced locally |
| --- | ---: | ---: | ---: |
| Qwen3-Coder | 16 / 15 | 8 / 7 | 5 / 5 |
| Gemini Flash | 8 / 14 | 5 / 9 | 5 / 8 |
| MiniMax M2.5 | 8 / 8 | 3 / 5 | 3 / 4 |
| DeepSeek v3.2 supplementary table | 1 / 0 | 1 / 0 | 0 / 0 |

The last table includes 44 infrastructure failures across its two
conditions. Preserve those labels separately from failed repairs.
[All outcome counts and IDs](results/pcrr/archive.json) can be
reproduced using `python3 -B -m bench.pcrr_archive "$root" "$root/archive.json" --fetch`.
No positive runtime is reported for the Qwen rows. The other tables
also lack complete timing. No matched cost comparison is possible.

Five of the nine locally accepted state IDs have no success in these
tables. The archives also report successes that Mosaic missed, for
example several of the identical Django 13660 submissions. **Do
not compare these as a leaderboard.** The paper uses one generation
per condition. Our search starts with the specific failing tests,
can try eight proposals, projects production edits, runs a different
judge and already knew which issues it was developing on. Only the
five local methods above share a search and evaluation protocol.

## Independent UTBoost follow-up

The [pinned UTBoost file](https://github.com/uiuc-kang-lab/UTBoost/blob/1b84ea3f9374226dada712ba8d1772d31389167e/assets/useful_scripts/augTest.json)
overlaps two of the eight nominated issues. Test **all** six distinct
nominations on those issues. The [additional results](results/pcrr/utboost.json)
leave the primary table untouched.

* On Django 11583, the additional method passed on every version
  including the base. It provided no new separation. The evolutionary
  proposal still failed a previously reserved method.
* On SymPy 17655, the two additional assertion groups distinguish
  programs that had passed the original contract. The single patch
  shared by reduction, evolutionary search and adaptive search failed
  both augmented functions. It lost addition of a point multiplied on
  the left by a symbolic floating-point scalar. The structural and
  context methods chose the same different patch. It passed the
  augmented suite twice. The original submission already satisfied
  these two functions but failed subtraction involving a tuple.

These 14 runs took 958.45 s elapsed and 85.42 CPU s including
reconstruction. The extra checks were authored outside this project.
This is a separate local replay, not a result certified by UTBoost.

```sh
python3 -B -m bench.pcrr_utboost "$root" "$root/utboost.json" --fetch
```

The Django file bundles the original test addition with the new one.
The driver reconstructs the incremental change and checks that it
preserves existing nonblank lines. The SymPy addition applies directly
to the checked-out test file. See the [transfer and behavioral
probes](PCRR_TRANSFER.md) for the remaining follow-up work.
