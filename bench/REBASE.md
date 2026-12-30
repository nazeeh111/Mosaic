# Can another failed program be a better merge base?

## Design before inspecting submissions or grading

Several methods on the [previous expansion](EXPANSION.md) reached a
public pass which the independent checks rejected. Others had trouble
using two changes to the same lines. Test a way to separate effects
that three failed versions display together. Use the **same sealed
gate** for every strategy. A public success of any type can still be
wrong. No searcher can see a gate result.

### Five further issues

The [pins](fresh.json) cover five Django issues in SWE-bench Verified.
We looked at counts of unsuccessful submissions, edited paths, number
of diff blocks, test counts, problem statements and the original Python
files. We chose tasks with multiple patches, at least two reported
target tests and a small public interface that can be exercised locally.
Earlier archive-wide screens already processed incoming text by machine.
A later base (`15916`) contains earlier edit-only support in the same
file. We saw this while inspecting the unchanged sources. This is
possible exposure for `14725`. No method can transfer code across
these five cases. Report that case separately too. Neither historical
contamination nor incidental prior exposure can be excluded.

| Issue | Editable file in Django | Public behavior |
| --- | --- | --- |
| 14155 | urls/resolvers.py | Show bound arguments without altering dispatch |
| 14608 | forms/formsets.py | Distinguish formset errors from field errors |
| 14725 | forms/models.py | Permit edits while preventing creation |
| 15741 | utils/formats.py | Accept deferred format strings |
| 15916 | forms/models.py | Honor inherited callbacks without losing overrides |

Freeze the [public checks](fresh_checks.py), proposal implementation
and ranking before reading submitted patches or the upstream diff.
The base may be used to debug the fixture. The five issue assignments
stay in the denominator even if a fixture or positive control fails.
Keep the same 30 archives and eligibility rule as [the expansion](EXPANSION.md).
Require Git application to the pinned base, one source path per task.
Never score a public pass as an independent success.

### Relative changes

Consider two programs B and C that each pass a check the other fails.
They can be far apart in a diff against the original repository.
Another failed version A may already have the part that B and C
share. Compute edits A → B and A → C independently. For example,
when both versions insert a block the repository does not have, only A
may supply coordinates **inside** it. Try copying the compatible
differences. Also consider a smaller transplant that changes one
location while preserving C elsewhere. Prefer pairs whose combined
observed passes cover more of the contract. Favor a third version
that isolates the gain without measured losses. Exclude programs that
cannot be parsed. A predicted gain must still survive the actual tests.

This is an application of three-way merging and analogical reasoning.
The proposed ancestor need not occur in Git history. Evidence that
B improves on A in one context does not prove that C will benefit.
A different base can change both conflicts and the vocabulary.
Compare the same rule restricted to the repository base to isolate
that choice. This experiment cannot establish priority.

### Scoring

* Freeze every arm before seeing any new independent grade. Test
  adaptive, paired, whole unions, greedy, consensus, additive,
  crossover and mutation, seeded random, original-base transfer and
  alternate-base transfer. Use seed 378 and at most eight new programs
  per arm, including any deletion checks. Use the original public
  checks on every eligible input and stop at a proposed solution.
  Do not infer passing behavior from an archive label.
* The primary comparison counts **new independent passes on all five
  assigned issues** against adaptive and the original-base ablation.
  Report input selection, rejected nominations, abstentions, misses,
  exceptions and broken setups. A different implementation must pass
  after a fresh Git application and a second execution. The unchanged
  base must fail, the upstream control must pass, and every distinct
  submitted version must fail the independent gate. Keep all unsuccessful
  searches. If a public baseline selected an existing patch, show it.
* Use mapped upstream Django test methods from the affected test
  modules. Check the controls and publish any skipped or unmapped
  outcomes separately. Record the method list and test mapping before
  executing new candidate gates. Run tests in fresh interpreters and
  restore the working files before each query. A syntax failure or a
  measured assertion failure rules out a pass. Unexplained runner
  failures and timeouts remain unknown.
* Retain candidate order, method costs and exclusions. Charge each
  method the measured public and independent checks it used, even if
  another method requested the same program. Show planning separately.
  These archives lack complete generation prices and times. Do not
  infer total dollar cost or a ranking of commercial harnesses.

### Fixed implementation

The [operator](rebase.py) enumerates unchanged combinations of the
edits relative to a chosen pivot. It tries each endpoint with all
compatible changes from the other and with each compatible single edit.
The priority tuple maximizes the number of jointly witnessed checks,
then the smaller unilateral gain. It minimizes the number of regressions
from the pivot to either endpoint and favors exclusive gains over the
pivot. Smaller edit unions, more changes transferred together, frequency
of the resulting program and its content digest break remaining ties.
Pairs with identical observed outcomes are allowed, with lower priority.
The ablation and treatment stop on the first public pass, abstain when
out of proposals and spend no queries on reduction. All ordinary search
arms use their standard reduction within the cap. All ten arms use
identical input order and take the first complete input if one exists.
An independent rejection ends that arm. We do not use it for another
attempt in this test.

The five bases failed between two and four public checks during fixture
development. The pre-existing source for `15916` already passes the
inherited child check but fails the direct and factory checks. Four
checks on `14725` and four on `15741` raised `TypeError` on the base.
An exception caught while exercising a named obligation is recorded as
a failure of that obligation. A broken interpreter, failure to load the
fixture or output protocol error is unavailable. Preserve these distinctions
in the released data. No archive candidate, reference implementation,
or upstream test result was inspected in developing these checks beyond
the source exposure described above.

### Independent method mapping

We sealed ten search policies in `2511c06` and ran the driver from
`dbcc818`. We saw public results for some submissions and the upstream
test diff headers before selecting the grading scope. The separate
dataset mapping was inaccessible from this environment. To define a
reproducible native gate from the pinned pull requests, use every
directly defined test method in each class containing a method with an
added line. [The names](fresh-methods.json) were fixed before measuring
candidate outcomes on that gate. The set includes thirteen touched
methods and 151 others across five issues in the same repository. It can differ from the tests
in SWE-bench. The gate omits inherited methods, tests outside those
classes and the rest of the project. We do not claim an official score.

Require each changed method to execute and at least one changed method
to fail on the base. Always retain skips. An error before a method can
run counts as unavailable. The control and gate records are kept apart
from public search. Each case must have a published decision for every
arm before any candidate is submitted to these tests.

## Results

**One new passing repair on five assigned issues.** Both the alternate
and repository-only merge bases reached it on their first proposal.
The second method had less planning overhead. There is no evidence in
this test for enabling alternate merge bases by default. The default
adaptive method found no new repair. Additive search, crossover and
seeded random search recovered the same program with more proposals.

A separate reader recounted the records. On the successful case both
merge methods used the **same repository pivot**, endpoints and rank.
None of the ten proposals that actually used an alternate pivot passed.
Seven submitted programs on 14155 passed the public suite. The chosen
program failed the two independent representation methods.

The [public decisions](results/fresh-search.json.gz) were published in
`2ef3376` before the [independent grades](results/fresh-grades.json.gz).
The ten methods used the same 56 distinct inputs. Of 150 original
submission slots, 58 were eligible, 50 previously reported successful,
37 outside scope, two unapplied, two missing or invalid and one too
large. Two eligible submissions duplicated a tree. Every distinct
input failed the independent gate. All five bases failed touched tests.
The corresponding upstream implementations passed both suites. No
independent methods were skipped.

| Issue | Inputs | Mapped tests | Result |
| --- | ---: | ---: | --- |
| 14155 | 21 | 5 | Every arm selected the same public success. It failed two independent tests. |
| 14608 | 3 | 75 | Five methods nominated the same new passing patch. |
| 14725 | 13 | 43 | Every method missed. Excluding this previously exposed case leaves one new repair on four assignments. |
| 15741 | 3 | 32 | All methods missed. |
| 15916 | 16 | 9 | No answer. Six arms encountered at least one unavailable measurement. |

On **Django 14608**, the inputs passed 71, 71 and 73 of 75 upstream
methods. One fixed the initial creation of an error list. Another fixed
the list created on a validation exception, but also altered initialization.
Combining only the relevant edits gave a different tree (`9c5d050b`)
from every input and the upstream source. It passed all 75 tests on two
fresh Git applications. This is a test-scoped recovery. The 25 excluded slots on this issue included 19
reported successes and six out-of-scope changes. Seven reported successes
already contained the identical file. The [additional comparisons](PROJECTIONS.md#additional-checks-and-the-wider-roster)
cover that distinction and tests with custom error classes.

### Work charged to each policy

| Policy | New | Rejected | Miss | Inconclusive | Proposals | Public / gate | Search s | Gate s | Child CPU s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Alternate bases | 1 | 1 | 3 | 0 | 25 | 86 / 63 | 2,410 | 3,033 | 209.5 |
| Repository base | 1 | 1 | 3 | 0 | 25 | 86 / 63 | 1,886 | 3,033 | 209.4 |
| Adaptive | 0 | 1 | 3 | 1 | 32 | 93 / 61 | 2,256 | 2,747 | 206.8 |
| Paired | 0 | 1 | 3 | 1 | 32 | 93 / 61 | 2,165 | 2,747 | 206.8 |
| Whole | 0 | 1 | 4 | 0 | 24 | 85 / 61 | 1,996 | 2,747 | 199.9 |
| Greedy | 0 | 1 | 3 | 1 | 32 | 93 / 61 | 2,183 | 2,747 | 207.1 |
| Consensus | 0 | 1 | 4 | 0 | 5 | 66 / 61 | 1,589 | 2,747 | 181.3 |
| Additive | 1 | 1 | 2 | 1 | 32 | 93 / 63 | 2,151 | 3,033 | 214.9 |
| Crossover and mutation | 1 | 1 | 2 | 1 | 32 | 93 / 63 | 2,113 | 3,033 | 215.8 |
| Seeded random | 1 | 1 | 2 | 1 | 29 | 90 / 63 | 2,017 | 3,033 | 210.7 |

Search includes proposal planning and public processes. The two merge
methods spent 586.0 and 40.9 seconds planning, respectively. Gate time
includes negative controls and every distinct input. Shared programs
were measured once and charged to each requesting policy. The table
counts a rejected nomination as rejected even if another input lacked
a public verdict. Ten of 238 distinct public measurements were unavailable,
two on 14155 and eight on 15916. All ten remain charged. The gate groups failed assertions and
runtime errors by affected test method. The [supplementary archive](results/projections.json.gz)
also preserves the runner counts of failures and errors, which may
include multiple subtests per method. The raw
observations distinguish an exception inside a named behavior from a
process that produced no valid result.

Positive controls added 431.9 seconds across the five issues. Grading
checkout preparation including the successful repeat took 263.1 seconds.
The comparison excludes downloads, data preparation and review. CPU is
for test subprocesses. Host scheduling delays were substantial. No
model was called during recovery. The time and price of the original
agents are unknown. The panels are selected and small, with no estimate
of general superiority.

### Reproduce

Run `python3 -B -m bench.verify_fresh` from current main for an offline
recount. The verifier checks the pool, every public trace and verdict,
controls, complete test sets, patch identities, independent repeats
and costs. It imports neither Django nor Mosaic. Running this verification
does not independently execute archived patches.

For live replay use the [native setup](README.md#reproduce), the pinned
Django sources and a fresh absolute `MOSAIC_BENCH_DATA`. Use a clean
checkout of `dbcc818` for preparation and public search. Read every
eligible patch in `fresh/<issue>/review` and inspect the pinned tests
and dependency setup before running any submitted code. Use a disposable,
credential-free environment.

```sh
python3 -B -m bench.fresh_pool --download
# Review the inputs before continuing.
python3 -B -m bench.fresh_search 15741 14608 15916 14155 14725
```

In a clean checkout of `2ef3376`, run the following commands with the
same data directory. Use your own empty output directory for new
archives. The search driver refuses to combine different versions
of the experiment. Use a fresh root for the current sources.

```sh
mkdir -p work/recount
python3 -B -m bench.verify_fresh --public --pack "$MOSAIC_BENCH_DATA/fresh" --results work/recount
python3 -B -m bench.fresh_gate map
python3 -B -m bench.fresh_gate controls 14608 15741 15916 14155 14725
python3 -B -m bench.fresh_gate grade 14608 15741 15916 14155 14725
python3 -B -m bench.verify_fresh --pack "$MOSAIC_BENCH_DATA/fresh" --results work/recount
```

The scripts use a shared base between candidate measurements on each
issue. Each test starts a new interpreter. The driver checks the
source before and after execution, restores the base and confirms
successful nominations in a new checkout. This arrangement assumes
trusted reviewed code.

## Recovery from live worktrees

We used the same three unsuccessful versions on **Django 14608** again
during development. The known answer and the earlier observations
informed the change here. Each program occupied a separate Git worktree.
The first and third were staged and then reverted on disk. The second
remained unstaged. The original commands and application times for the
agents are unknown.

The ordinary [worktree command](../docs/usage.md#recover-uncommitted-work)
used the five public behaviors, first discovering their test IDs and
then trying one new program. Both runs captured the same five views,
including the two reversions to the base. Each performed one discovery
and seven recovery processes including two fresh confirmations. In both,
the branch heads, index contents and target files matched before and
after capture and recovery. A separate test found that Git could refresh
unchanged index metadata. The final reader uses plumbing and compares
literal blob IDs. The two trials used different revisions of the reader.

| One proposal | Checks passed | Status | Discovery through audit, s | Recovery checks, s |
| --- | ---: | --- | ---: | ---: |
| Earlier order | 4 / 5 | Miss | 500.59 | 380.82 |
| Shorter source change breaks ties | 5 / 5 | Recovered | 322.14 | 271.40 |

The earlier order changed an initializer, hiding an error involving
missing management data. Preferring fewer touched characters kept the
initializer intact and combined two keyword insertions. The different
host loads, different readers and one observation per method preclude
any latency claim. Both methods made zero recovery model calls.

The earlier independent grade measured 71, 71 and 73 of 75 passes on
the original programs. The new patch matched the simpler original-base
transfer byte for byte. Fresh applications passed all 75 mapped methods
twice with no skips. The two test processes took 115.94 and 130.20
seconds, excluding checkout and setup. The seven previously excluded
submissions still limit the novelty claim to this admitted pool.

Check [the source-free record](results/worktrees.json.gz) locally.
A fresh execution needs the [same input cache](#reproduce) as the
earlier study, CPython 3.11.15 and a new output directory. The replay
constructs disposable Git worktrees, discovers checks, runs recovery,
audits the decision and calls the historical grader twice.

```sh
python3 -B -m bench.worktree_replay
python3 -B -m bench.worktree_replay --replay work/django-worktrees
```
