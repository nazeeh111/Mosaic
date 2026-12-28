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
