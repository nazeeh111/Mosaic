# When a worker showed only one changed file

A worker can inspect one file with `git diff -- path`, change it again
and submit a patch covering several files. The earlier command records
something useful about that file. It says nothing about the rest of the
checkout. Can this observation provide missing code at recovery time?

## Protocol

Start with all 56 [screened multilingual failures](CROSS_LANGUAGE.md).
An initial text scan looked at successful tool actions, diff headers,
paths, lengths, archival prices and whether the text occurred inside
a complete diff. Some examples were seen in earlier studies. Thirteen
traces contain a plain diff limited to fewer files than the submission.
[Pin](fragment-inputs.json) the task, statements and base files for those
cases, using the original [trajectory archive](multilingual.json).
Report every episode in the screen. Preserve duplicates, rejected events,
failed setups and unsupported cases. This is a selected, historical study.

* Accept a tool result only for a matching successful call and literal
  file arguments in scope. Require successful Git application against
  the pinned source and verify the actual paths. Archive commands are
  never executed. Preserve only the supplied file contents. Count a
  file version as additional if no complete observation or the base
  already contains those bytes at that location. A fragment can repeat
  a known change. Count actual new file versions separately from events.
* Scope the first executable comparison to both Ruby issues with
  partial observations (Jekyll 8761 and 8771) and both C++ issues
  (fmt 3158 and 3863). These have local interpreters or compilers. Keep
  all four assignments even if there is no new file, a setup fails or
  a submitted patch already passes. No claim about other languages.
* Use the stated public problems. On Jekyll exercise document names
  and incremental regeneration after data changes. On fmt exercise
  character ranges under the requested format modes. Freeze public
  checks and policy before grading. Use the upstream tests or separate
  behaviors on other inputs as an independent gate. Require the original
  and upstream controls to disagree as expected. Document any limits,
  dependencies or substitutions. Review participant changes before running.
  Preserve unscored tasks, including incompatible tools.
* Compare full-snapshot selection, adaptive search on complete inputs,
  whole-file replacement alone, adaptive search with fragment edits but
  no special priority, and the integrated search. Also run matched
  neighbors, additive effects, greedy, evolutionary and seeded random
  search with the enlarged edit vocabulary. Use seed 378 and at most
  eight additional distinct programs per method, without reduction.
  Any program constructed from a partial observation pays for a proposal.
  A fragment is never a measured complete input. Reject invalid combinations.
  Stop at the first public success and seal all choices per issue before
  independent grading. No model calls in recovery or grading.
* Record repeated gate outcomes on fresh Git applications. Recheck the
  base and every distinct complete observation independently. Count a
  new solution only if all of those fail, the candidate differs from
  all of them, and both fresh tests pass. The archive cannot rule out
  unrecorded intermediate trees. Account for setup and import, checks,
  generation, search, failures and repeat costs. Retain unknown timing
  and pricing explicitly. A structural gain cannot establish a recovery.

## Calibration before candidate execution

The [archive screen](fragment_screen.py) found 36 partial outputs in
13 of 56 trajectories. Git reproduced every one. We checked each file
against both object ID prefixes in the archived diff. Seven episodes
supplied 12 versions absent from the base and the same worker's complete
observations. The Jekyll cases supplied one and four, fmt supplied zero
and two, Terraform supplied two and Lombok supplied three. The other
43 episodes supplied no eligible partial event. One complete diff from
Lombok 3674 was rejected. The [records](results/fragment-screen.json)
include every episode, earlier recorded costs, both import times where
there was a partial diff and the original error label.

We inspected submitted source changes before candidate execution. Initial
control trials found two distinct problems. Apple Clang 21 rejected old
fmt headers in C++23 constant evaluation. A temporary setup script ran
Git inside a parent repository and the changes did not land, despite
a zero exit status. A byte comparison exposed the missing change. The
revised controls apply in an isolated directory with Git discovery
stopped at its parent and check the new file ID for every hunk group.
[Setup receipts](results/fragment-setup.json) preserve the initial
untimed log digest, the second attempt (all its reference rows are
invalid) and the corrected reference executions. They are separate
from the timed comparison.

* Both Jekyll controls now discriminate. Use Ruby 2.6.10, the real
  document, drop, data reader and regenerator code for the relevant
  tasks, a minimal Liquid interface and filesystem fixtures. Build a
  fresh reader and regenerator for each simulated build. The 8771
  reference adds its own DataHash and DataEntry helpers to track
  access from a page. The independent checks exercise 20 file names
  and 24 build sequences including unrelated changes.
* **Both fmt assignments remain unscored on the original contract.**
  On 3158 even the upstream control cannot compile the transformed
  range example on this host. On 3863 the literal issue example expects
  bare text for `s`. The upstream test instead expects surrounding
  quotation marks. The reference fails two public checks on the
  original interpretation. Keep those failures. Before any candidate
  run, add separate diagnostic comparisons with header-only C++17.
  On 3158 follow the upstream nested-character vector regression,
  checking 35 other formats and inputs against the reference. On 3863
  adopt the upstream quotes, checking 108 other outputs on vectors and
  lists. These diagnostic results do not replace the two primary cases.
* Run all ten methods under the limits above. For each method keep
  ordered tree identities and measured planning cost. The file-only
  baseline applies entire observed files to measured anchors. Unranked
  uses the same edits with that step disabled. An explicit C++ error
  in a candidate header rejects the program. Other execution problems
  remain unknown. Check every public answer twice, including selections.
  Grade only after writing the public decisions to disk.

## A bounded next task on Jekyll 8771

After the independent rejections we compared the three output sequences.
Both the terminal and upstream change regenerate a reader when its data
changes. The terminal also regenerates a page that never read that file.
The unchanged base preserves the unrelated page but misses the update.

Use this disclosed counterexample as a new public task. In one directory
read a data file when rendering the page, in another omit the read. In
both directories compare the initial build, an unchanged build, a build
after changing that file, and another unchanged build. Require exactly
the initial and dependent rebuilds. [The check](fixtures/reader_gap.rb)
runs the actual proposed Ruby files using the same reader fixture.
A program rejected by the Ruby parser fails both checks. A runtime
exception must be traceable to a tested source path to count as a
failure. Unexpected errors and timeouts leave the result inconclusive.

Run the released CLI on the two pinned source files in a scoped Git
repository. Its commit also contains the fixture. The upstream control
has two additional classes unavailable to search. Validate the original
and the submitted program before exhaustive testing. Keep the observation
limit explicit. There are fourteen edit positions and 3,072 admissible
combinations in the current representation. Do not claim exhaustion
until every one has a measured result. Verify the final card through
audit and reproduction. This exercise can only bound the current search
space. Future agents can introduce new code.

## Results on four assigned issues

**Zero new independently accepted programs** on the two calibrated
Jekyll cases. All methods selected the same two submitted programs.
The 8761 submission matched all 20 file-name examples twice. This
limited check omits the separate excerpt behavior in the upstream
change. On 8771, twelve of 24 build sequences differed. The proposal
regenerated pages after unrelated modifications and additions. After
file removal it also stopped regenerating sooner than the historical
control. Both repeats gave the same disagreement. None of the methods
found a public solution on either additional fmt diagnostic. Compilers
rejected 25 of 52 programs on 3863. All 30 on 3158 ran. These counts
include the base and submitted tree and exclude the reference.

The four source trajectories cost a reported **$6.1456 for 298 calls**.
Their observed time spans sum to 1,798.6 seconds. Recovery used no
model calls. The [native records](results/fragment-comparison.json.gz)
contain all 40 decisions, 86 public measurements, independent confirmations,
patch digests, original inputs and calibration. Each row below includes
the two supplementary C++ diagnostics in addition to the two Jekyll
issues. A cheaper method did just as well on these tasks.

| Method | Additional programs | Public executions | CPU seconds | Elapsed seconds |
| --- | ---: | ---: | ---: | ---: |
| Select complete inputs | 0 | 8 | 37.8 | 1,005.6 |
| Prior adaptive | 16 | 24 | 72.9 | 1,950.1 |
| File replacement alone | 7 | 15 | 58.4 | 1,607.9 |
| Extra edits without priority | 16 | 24 | 77.8 | 2,187.5 |
| Adaptive with fragments | 16 | 24 | 76.0 | 2,081.1 |
| Matched neighbors | 16 | 24 | 78.7 | 2,211.8 |
| Additive | 16 | 24 | 78.9 | 2,236.0 |
| Greedy | 16 | 24 | 81.5 | 2,303.8 |
| Crossover and mutation | 16 | 24 | 83.3 | 2,436.9 |
| Seeded random | 16 | 24 | 76.5 | 2,151.5 |

The local costs include Git preparation, import, search, independent
checks on the four bases and four complete inputs, four confirmations
and both positive control phases. Charge a shared check once per
requesting method. Exclude the archive survey, downloads, fixture
design, setup errors and later verification. The records retain survey
time and the available setup measurements. The first setup attempt
was untimed. Host contention was substantial. Neither the original
generation latency nor an all-in price for local compute is available.

## Reproduce

Run the offline verifier with `python3 -I -B bench/verify_fragments.py`.
For a live comparison use the sources at `54b3734`, Python 3.11+, Git,
Ruby, a C++ compiler and a disposable environment on a Unix host. Inspect
all inputs, generated patches and trusted fixtures before execution.
The screen downloads public data and applies patches with Git, without
running candidate programs.

```sh
python3 -B -m bench.fragment_screen
# Inspect work/fragments/review, the pinned sources and the fixtures here.
python3 -B -m bench.fragment_replay search
python3 -B -m bench.fragment_replay grade
```

From current source, supply the verifier with the absolute path to
the new screen directory and the directory holding `trajs`. Use a fresh
output file. This checks file selectors and both file IDs directly
against raw tool outputs without using Mosaic's parser.

```sh
python3 -I -B bench/verify_fragments.py --sources "$SCREEN" --traces "$TRACES" \
  --pack "$SCREEN/study" --screen "$SCREEN/screen.json" --file work/new-comparison.json.gz
```

## Exhaustive result and live handoff

On Jekyll 8771, **no program in the 3,072-element search space passed
both checks**. With the base as witness, the task for a new worker is to
rebuild the page that read the changed data while leaving the other page
alone. This is the smallest possible gap in this representation. The
base passes only the second check and the submission only the first.
Consequently neither check alone can explain all the failures. The
historical fix passes both, so the limitation is in the available edits.

| Outcome | Programs |
| --- | ---: |
| Stale price after a change, unrelated page left alone | 1,260 |
| Both pages rebuild after a change | 120 |
| Extra rebuilds on unchanged inputs | 240 |
| Missing method | 1,092 |
| Name lookup error | 360 |

The [second check](fixtures/reader_pair.rb) uses two pages on one site,
a different data file, a rendered price, and four builds sharing a
metadata file. The control changes the price only on the page that
reads it. The original and submitted files reproduce the two opposite
failures. The first calibration lacked a document class that the upstream
control refers to when dispatching a dependency. A small stub fixed
the fixture before enumeration. The second checker reconstructs insertions
from the archived file displays and pinned base. At each offset it
independently considers no change or exactly one available insertion.
It verified all source hashes. The 1,620 programs without an exception
made identical rebuild decisions for both pages. The other 1,452
matched the error classes from the first run. No error was graded as
a working behavior. Both experiments use focused fixtures with the
real reader and regenerator. Neither runs a complete Jekyll site.

The shortest recorded path from the original witness to a program
passing the reader check takes four edit operations. Allowing a starting
program with the same verdicts identifies a **single 23-character
addition** in the regenerator. In the [record](results/reader.json.gz)
the starting set of edits is 11 and the ending set is 27. They differ
only by edit 16. It broadens the page regeneration condition to ask if
data changed. It lacks the link between that page and the data it read.
The live `reproduce --pair` check applied the transition with Git, reran
the witness and both endpoints and reproduced exactly that gain and loss.

### What the interruptions cost

The archive reported $2.1419325 for 86 calls spanning 695.07 seconds.
Recovery made zero model calls. The first environment produced 1,395
measurements over 8,251.21 seconds of test time before a restart changed
the tool path. None entered the new search. Under a fixed path another
interruption left 738 measurements. The final invocation reused 734
of those records. It measured the base again, made 2,337 new proposals
and confirmed the witness twice. Including three later reproduction
measurements, the fixed environment used 3,081 test processes and
7,122.81 seconds of test time. Total recorded test time across both
environments was 15,374.02 seconds for 4,476 processes. Setup, interrupted
in-flight processes without results and unrecorded overhead make full
campaign latency and compute price unknown.

The final recovery command alone took 5,549.74 seconds and 578.57 CPU
seconds. Audit took 33.55 seconds. Reproduction took 42.45 seconds
including audit and 6.40 seconds of checks. The separate two-page run
took 491.71 seconds and 51.15 CPU seconds for 3,072 programs plus three
controls, using one fresh Ruby child per program. The two drivers have
different instrumentation and workloads. These times cannot establish
a speedup for equivalent work.

### Verify or reproduce the diagnosis

Run `python3 -B -m bench.verify_reader` offline. Add `--sources "$SCREEN"`
to reconstruct all programs from the raw files prepared above. The
[verifier](verify_reader.py) compares all admissible combinations,
checks the two verdicts, and enumerates every eligible transition
independently of Mosaic's planner.

For fresh measurements on a Unix host with Ruby and fork support, use
a fresh screen directory. Inspect the displayed changes and fixtures.
The first search ran from `7976804`. Audit and pair reproduction ran
from `3a4ac8a`. Use the same Python executable and PATH throughout.

```sh
python3 -B -m bench.reader_gap --out "$SCREEN"
S="$SCREEN/reader-state"
python3 -B -m mosaic --state "$S" recover --method smallest --budget 4096 --no-reduce --reuse
# Expected exit 1 with status exhausted. Set R to the printed directory.
python3 -B -m mosaic --state "$S" audit "$R/report.json"
python3 -B -m mosaic --state "$S" reproduce "$R/next.json" --pair > "$SCREEN/replay.json"
python3 -B -m bench.reader_check "$SCREEN" "$R/report.json" --out "$SCREEN/second.jsonl"
python3 -B -m bench.verify_reader --sources "$SCREEN" --report "$R/report.json" \
  --second "$SCREEN/second.jsonl" --replay "$SCREEN/replay.json" --file "$SCREEN/checked.json.gz"
```

Keep the raw receipt private. It contains the proposed change. A single
uninterrupted run should need fewer executions than this interrupted one.
