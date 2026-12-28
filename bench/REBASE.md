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
