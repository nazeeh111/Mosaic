# Where passing programs disagree

Two implementations can pass the same tests yet disagree in use.
[The challenge command](../mosaic/challenge.py) looks for a small
call that exposes a choice. It requires an explicit answer before
turning that behavior into a check. The question is whether it finds
**useful questions** on unfamiliar code. No program receives credit for
correctness just because another one differs.

## Results at a glance

| Panel and budget | First automatic result | After inspecting the failures |
| --- | --- | --- |
| [Five text libraries](results/challenge/libraries/library.md), 128 inputs per pair | No differences | One exact regression using old tests |
| [Six historical pairs in three more projects](results/challenge/transfer/README.md), 128 per pair | Three confirmed defects, one invalid call, two unsupported | Six confirmed defects |
| [29 eligible QuixBugs pairs](#what-the-first-algorithm-questions-exposed), 128 per pair | Nine confirmed defects, versus 12 for embedded examples | 21 confirmed defects |

The last column is development evidence. Each panel was examined before
that replay. Do not use those scores as an estimate for a new project.
The historical pairs use public upstream code in local Git fixtures.
They measure discovery with two candidates already in hand. No new
implementation is synthesized in this experiment.

The first two library panels had different entry criteria. The second
used focused upstream definitions with a small import scaffold. The
first used Python packages and longer test suites. The algorithm panel
is separate from both. The protocol, comparator and judge were frozen
independently of the implementation within one project. No external
laboratory is claimed.

One later [wrapper replay](#public-wrapper-replay) found four differences
on the five text pairs. Those calls include an exception-class change.
Only the table's original scores are used for the blind comparison.

## Freeze before execution

The implementation and the two panels were prepared separately.
The implementer knew the selection criteria, panel sizes, input types,
safety constraints and the number of calibrated library tests.
Individual libraries, patches, cases and regression examples were
withheld from the implementer. The algorithm collection is public and
could be familiar. This is separation within one development effort.
It does not establish that the underlying problems are novel.

* **Libraries.** Search a preselected roster of 16 projects for pairs
  with a named function, previously passing calls and a later upstream
  regression. Keep all five calibrated pairs and record exclusions.
  Use Git snapshots of both versions, with the older tests only.
  Try automatic function selection, then the declared public API
  separately. Neither attempt receives argument hints. Compare with
  the old calls and their deterministic mutations. Repeat any apparent
  distinction and check validity against the public API. Record
  differences outside the bug separately. Only after locking the
  answers, replay later regression inputs as a diagnostic.
* **Algorithm pairs.** Start with all 40 Python pairs at the
  [QuixBugs pin](https://github.com/jkoppel/QuixBugs/tree/4257f44b0ff1181dedaedee6a447e133219fcebf).
  Nine need custom data structures and two return generators. Keep
  those exclusions visible. The 29 other pairs get no input hints
  or named target. Compare against fixed boundary inputs, seeded
  generation and literal source examples. Include misses, nontermination
  and invalid calls. Report the validity and usefulness of the first
  result separately from the best input a method happened to try.
  Check the role of common passing tests after sealing the decisions.

Use at most 128 distinct inputs per comparison, no model calls for
search or replay, and charge fresh executions and failed attempts.
Measure the two panels separately. Require the observed distinction
to survive a fresh process. Keep invalid arguments, unsupported cases,
nonrepeatable behavior and errors separate from confirmed findings.
Neither answer is automatically a reference.

The private input records below are bound by SHA-256. They contain
test material and local setup details. Reproduction requires the
original projects, not just these identifiers.

| Preregistration | SHA-256 |
| --- | --- |
| Project roster | `2855b7aa947b7b1ffd2736775b88dbd406040a555b7846b4cb5f52c57e25407f` |
| Project protocol | `3fb4bdf3accf6d074be48d8a70db15245db50536aff52cee036346db64d61d08` |
| Project scoring | `ca6a8fde8f361a7787ca75713dc744e287c1ee98a8e5aa16416371ec2dc5766f` |
| Project controls | `3aa922a8e707858907f45df0fd43118cc4c4b5e3c5fd888121205bf1c3790a0c` |
| Later input list | `2e694d14f181450f3cbc02dc56841f0fc0a8c01d113bb9a0a0871e01a2f4729e` |
| Algorithm roster | `1083352df1e1db75bee883a07eb05bf541bb71acd83917dfc6ff87ad72294013` |
| Algorithm protocol | `f5f1ed3c76baeabc465af4647d6e37a4343354d008c429367d321d963870ad5c` |
| Algorithm controls | `edea90a576e76ca53d58df4447368aa414b93ce746011f9c3a1d9f11653065ed` |
| Algorithm driver pins | `abf0454ba96ab59410ed0ece241d6ef2c0318f9a39925ad0f1cbccdcfcee9045` |

### First run and follow-up protocol

[The first implementation](https://github.com/nazeeh111/Mosaic/commit/c204254e71b0cae8bb49051c64815010f48befe9)
produced these decisions before the independent grade.

* [Library decisions](results/challenge/libraries.json) and [execution costs](results/challenge/library-costs.json)
  show zero discoveries among five pairs, even with the function named.
  This includes three automatic selection failures and a timeout when
  the entry point was supplied. A separate control mutating real calls
  from older tests distinguished two pairs. Supplied regressions count
  only as diagnostics.
* [Algorithm decisions](results/challenge/algorithms.json) include 19
  differences, nine searches without a difference and one inconclusive
  search. The separate input validity scores follow below.

For a follow-up, trace only the older tests to discover the entry point
and arguments. Keep the same 128-input limit. Run both automatic and
named entry points, with no hand-supplied values or case-dependent retries.
The five original pairs are development evidence for this change.
Aggregate counts and some library names and function paths in error
diagnostics were visible to the implementer. The patches, individual
examples and later input values were withheld.

A separate prospective library panel targets six cases with at most
two per project and one per function. The selection protocol was frozen
before search at SHA-256
`60d41167ef0607795b90b5ada5b49e19f9a6b303c569b7cc18000009875ff50c`.
Keep project names, repairs, sample inputs and scoring material separate
from policy development until the next implementation is pinned.

## Library results

The [first study](results/challenge/libraries/library.md) screened 16
libraries. In total 300 tests passed on both revisions of the five
selected pairs. The first search found nothing even with the entry
point supplied. Replaying older arguments alone also yielded zero.
Mutating characters in those arguments distinguished two pairs. With
a known failing input supplied, the command instead produced five
verified standalone tests. Twenty independent executions of the exports
agreed. The supplied calls receive no automatic discovery credit.

The [tracing revision](https://github.com/nazeeh111/Mosaic/commit/8de143a67cf06d63ab9f69bba81a4970222c2005)
found the exact later two-character input for mslex in both automatic
and named mode. Combined measured cost of this study including the
failed searches was 1,935.96 seconds and 123.14 CPU seconds. A later
[automatic recheck](results/challenge/libraries/development.json) at
`dba68fd` still found only that pair. It selected the intended function
for three of five. The other two were helpers. The recheck took 368.60
wall and 19.69 CPU seconds, plus 1.67 and 0.13 for a startup check
that incorrectly assumed the fixture HEAD pointed to its second commit.
The recheck verified both pinned IDs directly.

On the [prospective six-pair panel](results/challenge/transfer/README.md),
the same frozen tracing revision found three historical defects in
automatic mode. Naming the function returned the same three. One other
difference used an unsorted list in an API requiring sorted input.
Two functions returning named tuples were unsupported. A prior full
attempt failed during cleanup under a restricted temporary directory.
The entire panel was repeated with the standard temporary directory.
The reported 1,689.55 wall seconds and 93.75 known CPU seconds include
the failed cohort and the environment diagnosis. There was no independent
search competitor in this second panel.

### Development recheck after disclosure

The [revised command](https://github.com/nazeeh111/Mosaic/commit/dba68fdcc20ce95d1a3dd514f2e4c6c75b1d407e)
recognizes named tuples and variadic calls, prefers observed order,
and moves numeric arguments together as well as singly. Repeating the
automatic search on all six exposed the historical defect on each.
Two questions exactly matched a preselected failing call. The frozen
judge checked the calls in both orders in 24 fresh processes. The run
took 426.85 wall and 22.10 CPU seconds including the replays. Its
[receipt](results/challenge/transfer/development.json) is separate
from all prior evidence.

Run these checks offline from the project root. The transfer checker
validates both passes against the original defect predicates. The
algorithm checker recounts decisions, repetitions, exclusions and costs
from the published records.

```sh
python3 -I -B bench/results/challenge/transfer/transfer.py audit
python3 -B -m bench.verify_algorithm_grade
```

### Public wrapper replay

Two suites passed text to objects while Mosaic chose an internal helper.
The tracer now checks for a public wrapper that forwards the same
argument. Text mutations include repeated fields, punctuation and
calendar boundaries. These changes were motivated by inspecting the
five pairs, including the later regression inputs.

On the [first attempt](results/challenge/libraries/wrappers-timeout.json)
three comparisons distinguished the versions, one missed and Mistune
timed out. This cost 936.19 wall and 32.83 CPU seconds. After removing
redundant line tracing on platforms with a CPU timer and expanding date
mutations, the [next attempt](results/challenge/libraries/wrappers.json)
selected all five intended APIs. Using the same 300 prior tests and
128 inputs per pair, it found differences on mslex, tomli, pyjson5
and Python-Markdown. Both tomli versions rejected an invalid date
with different exception classes. Mistune finished without finding
a difference. The second run took 327.62 wall and 21.81 CPU seconds.
These are observed distinctions without a fresh blinded grade.

To repeat the second run, use [601c733](https://github.com/nazeeh111/Mosaic/commit/601c7330b9ab6e75a213b03ee69166de7da18f50)
and the [profiled fixtures](results/challenge/libraries/library.md#rebuild-without-importing-repositories).
Run the automatic half of the commands. In these two diagnostic files
`pin` is the first 40 hexadecimal characters of the SHA-256 digest
of the concatenated `mosaic/challenge*.py` files in filename order.
The earlier diagnostic used an intermediate working copy.

## What the first algorithm questions exposed

Use the [40 Python pairs](https://github.com/jkoppel/QuixBugs/tree/4257f44b0ff1181dedaedee6a447e133219fcebf)
from QuixBugs. Nine pairs require a custom adapter and two return
generators. The remaining 29 had different Python implementations, a
top-level function and JSON tests. Code and example bodies remain with
the authors. Review the [license](https://github.com/jkoppel/QuixBugs/blob/4257f44b0ff1181dedaedee6a447e133219fcebf/LICENSE)
and [upstream caveat](https://github.com/jkoppel/QuixBugs/blob/4257f44b0ff1181dedaedee6a447e133219fcebf/legal_notes.txt)
before reuse.

An independent evaluator pinned the roster, input-domain predicates,
mathematical checks and controls before running the subjects. Each Git
fixture held only one Python file, committed first in its original form
and then with the upstream correction. Run automatic discovery with
no hints. Cap each search at 128 distinct inputs. Compare against
fixed boundary values, seeded random values and literal calls copied
from examples in the original source. The first two controls use only
required positional arity. Literal extraction uses Python syntax and
does not execute strings or use printed answers. Choose the first
stable split, preferring two ordinary returns. Neither implementation is assumed correct.

After sealing the first choices, replay each recommended call twice
per version in independent processes. Count an in-domain distinction
only when the call satisfies the frozen input constraints and produces
different stable outcomes, at least one a return value. Count a defect
exposure only when a separate specification rejects the original and
accepts the correction. These labels require expert work. They are
not available during automatic search.

| Method | Questions | In domain | Defect exposed | Exposed on 22 shared-pass pairs | Input trials | Wall s | CPU s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Mosaic | 19 | 10 | 9 | 9 | 2,471 | 503.63 | 40.04 |
| Fixed boundaries | 20 | 10 | 9 | 9 | 3,712 | 177.16 | 11.84 |
| Seeded random | 20 | 8 | 8 | 8 | 3,712 | 179.44 | 11.36 |
| Literal examples | 12 | 12 | 12 | 11 | 28 | 88.04 | 6.74 |

Mosaic returned no difference nine times and an inconclusive result
once. Nine questions violated input constraints. One involved a
dictionary whose recorded encoding differed between runners. It was
originally flagged as a replay mismatch. The decoded observations
match, but the input is still invalid. On a square-root example two
different values met the same error tolerance. A disagreement alone
cannot establish a bug.

For the separate shared-pass comparison, open the original example
tables only after locking the decisions and controls. Use Python equality,
the published square-root tolerance and the published tuple conversion.
Of 231 examples, two were skipped upstream and 59 were unknown under
the resource and type limits. Every measured corrected result agreed.
Twenty-two pairs had both a confirmed example passed by both versions and
another accepted only on the corrected version. The first shared pass
serves as a weak check. Mosaic exposed six defects the literal method
missed and missed eight exposed by the literal method. The boundary
control tied, gaining three cases and losing three. On the 15 pairs with
complete results after skips, the four exposure counts were 7, 7, 6 and 8.

The method clocks measure CLI invocations for Mosaic and private control
drivers for the alternatives. They include unequal process and replay
overhead. All six recorded commands together took 1,526.55 wall and
119.73 CPU seconds. This covers Git setup, all searches, confirmations,
original tests and a failed original-test startup that cost 4.48 wall
and 0.24 CPU seconds. The first attempt stopped during a digest check
before any subject call. Costs exclude downloads and evaluation design.
No model made a recovery or judging decision. This small algorithm
collection gives no estimate for live repositories.

Run `python3 -B -m bench.verify_algorithm_grade` to check the
[reduced record](results/challenge/algorithm-grade.json.gz) against
the [first decision hashes](results/challenge/algorithms.json).
The offline checker recounts eligibility, repeated outcome hashes,
paired results and charges. It cannot independently infer semantics
from hashes. To repeat discovery, check out Mosaic at `c204254` using
CPython 3.14.7. For each reviewed `python_testcases/test_NAME.py`
with `json_testcases/NAME.json` and a supported return type, create a
new Git repository with just `NAME.py`. In consecutive commits copy
the unchanged files from `python_programs` and `correct_python_programs`,
respectively. Run `mosaic challenge --git HEAD~1 HEAD` in that fixture.
Do not provide test examples or hints. Record timeouts as unknown.

### Repeating the algorithm panel during development

The same 29 fixtures were rerun after the results were known, using
`dba68fd` and the same 128-input ceiling. The [development record](results/challenge/development.json.gz)
contains the new decisions and repeated observation hashes. A change
that mattered here was to read older module-level examples, including
keyword arguments that map to consecutive positional parameters.
Prefer an observed call when it already separates the programs.

The new run tried 2,884 inputs and proposed 24 differences. After 96
independent replays, 22 inputs met the frozen domain constraints.
Twenty-one exposed the defect, including 12 on examples and nine on
other inputs. On the 22 pairs with a shared passing test, the result
was 20. Two emitted calls were invalid and the square-root difference
still satisfied both tolerances. Five searches found no difference.

The measured cost was 1,945.18 wall and 94.61 CPU seconds. This
includes a 16.07 wall and 0.84 CPU second failed grading invocation
that stopped on an output-directory check. The judge then used its
own output tree and rechecked all questions. Neither this rerun nor
the six-pair replay restores the independence of the initial comparison.
