# When every archived agent missed

## Protocol before running the submissions

In 30 pinned result archives covering 500 SWE-bench Verified issues,
81 issues had no reported resolution. That includes invalid attempts.
We inspected the paths and selected two issues with many distinct
single-file submissions. We have seen the public issues, unchanged
source, proposed lines and archive status. We ran the new checks on the
base. The choices below precede execution of the pool on these checks
and inspection of upstream solutions or regression diffs. The tasks
are selected development work. Do not infer a rate for the 81, for
the full benchmark or for newer models.

* [SymPy 12465](https://github.com/sympy/sympy/issues/12465) describes
  subclass construction losing the requested type. Many agents changed
  some factory calls. A subclass or its child should retain its type
  through other factories, resizing, inversion, multiplication and
  related operations. Use 31 [public comparisons](fixtures/receiver_cases.py).
  Six passed on the unchanged base. Array values and ordinary behavior
  also matter. Preserve module-level entry points.
* [Django 29205](https://code.djangoproject.com/ticket/29205) reports
  optional and required subfields. The original post asks about
  validation. The follow-up shows that changing the parent flag also
  marks an optional HTML input as required. We chose to preserve
  validation and check per-child rendering when the parent is required.
  Ten of 15 public checks passed on the unchanged base. The eligible
  submissions all change `fields.py`. Include `boundfield.py` and
  `widgets.py` in the declared repair scope for every method. This
  is analyst-supplied localization. The separate seven-check fixture
  from another session remains sealed with SHA-256
  `ca3e980525c7b1b140c57435474b4d17be5a9b247faf297049c222f4a95dbf25`.

Use [the original admission rules](sources.py) with all
[30 archives](expansion.json) and [these task pins](receiver_pool.py).
Keep every exclusion. Nineteen submitted patches apply on each task,
yielding 15 distinct SymPy programs and 17 Django programs. Compare
each winner with excluded target-file changes where feasible. An
unapplyable patch or a missing log is not a measured failure.

### Comparisons

Charge each method for the base, every distinct eligible program and
up to eight new proposals in order. Use seed 378. Start with individual
selection, whole unions, adaptive search, frozen search, paired, greedy,
consensus, additive, evolutionary and random policies. Include the
existing opt-in propagation and composition policies. Reuse identical
program measurements across methods while charging the full trace to
each. Keep planner time separate. A checker that cannot load a program
is unavailable. A check that catches an exception records its type and
a failed obligation. Preserve failures and incomplete searches.

The research hypothesis is that failed programs reveal a recurring
relation between an operation and the object that should receive it.
An observed factory redirection might extend to more calls even
where the local receiver has a different name. A guard applied to
individual children might belong at another use of the same property.
Develop these rules from the public evidence. Compare with direct
base-only rewriting and the best relevant single worker. Disclose
where a simpler alternative ties or where the new search relies on a
manually designed grammar. Freeze the rules and selections before
opening either task's upstream diff. No model calls within recovery.

### Independent checks

Use fresh processes and upstream regressions for the controls, each
eligible original and every nomination. Confirm positive nominations
twice. Check any secondary panels and compare against the historical
repair. If the public contract differs from the upstream behavior,
retain both results. A genuinely new repair requires a passing
independent measurement, no passing eligible original and new bytes.
A further claim of dependence on multiple workers requires a separate
ablation. The source archives contain proposals and outcomes, without
consistent prices or original inference timings. Report them as
unknown. Keep raw code and private measurements local.

## Frozen receiver proposals

This step follows the initial public measurements and precedes the
upstream diffs and both independent gates. The best measured input
on 12489 passed 17 of 31. Five other inputs failed to load. On 14034
no input improved the base's 10 of 15. We keep the five unavailable
observations separate from usable failures.

* A [factory rule](receiver_rules.py) follows a module alias to a
  static constructor that allocates its owner. It changes allocation
  to use a class argument and redirects calls according to whether
  each site runs on an instance, class or static method. A copy
  shortcut must preserve the requested type. Compare with omitting
  that guard, moving only factory calls, and changing the spelling
  of the runtime class lookup. SymPy's plan digest is
  `b0706f895e450b99e902ade3c0a62db31631e2bc53a034abe7765f4323dae196`.
* The second rule finds a switch between applying a flag to a group
  and checking a property of each child. It finds another module
  writing that flag for the whole group and proposes spreading the
  assignment over paired inputs and outputs. It assumes matching
  order, plural attribute names and a consistent eligibility check.
  Compare with omitting that last condition. Django's plan digest is
  `1cb545a8e749e496e75a44b49ae97f0ff21a3e80601bb678ee14a99fafee33bf`.

These are small grammars designed for these cases. All three variants
of the evidence supply, base alone, one measured donor and the entire
pool, give **identical primary patches** on each task. This is known
before executing the proposals. The pool helped us see which changes
to investigate. A positive result cannot establish a benefit from
pooling for this step. [The generator](receiver_lift.py) records the
witnesses and all six distinct proposals.

For SymPy the first program is `37684cce`. For Django it is `7cfb0f17`.
Grade every public success, every eligible original, and the base and
reference controls. Record every miss from the
[other planners](receiver_search.py). Only the first program of each
method counts for first-proposal comparisons.

## Public selection

The [complete public record](results/receiver-search.json.gz) has
canonical digest `b6e6dceef1f6ef855ad8709c1850bacd7c231697d55df8effa932b8bfde923e3`.
Of 88 distinct SymPy programs two met all 31 public checks. Of 78
Django programs one met all 15. These counts include the bases and
original submissions. Twenty-four and ten programs respectively could
not load. No comparison policy nominated a solution. Inconclusive
searches remain distinct from exhausted budgets. Recount the traces
and charges with `python3 -B -m bench.verify_receivers`.

Grade both complete SymPy programs (`37684cce` and `5fb4f595`) and
the complete Django program (`7cfb0f17`). The two primary nominees
are unchanged. In addition to the upstream checks, compare
[the SymPy programs against lists](fixtures/receiver_panel.py) on
every permutation through size four, using the original class and
two levels of subclassing. This separate panel was written after the
public selection, before opening the upstream changes. Evaluate the
base and historical change as controls. Score value errors, exceptions
and wrong result types separately. The historical implementation may
not meet every broader requirement.

## Results from fresh checkouts

The [graded records](results/receiver-grade.json.gz) cover all 32
eligible input programs, both bases, both historical fixes and two
fresh executions of each of the three nominated programs. The base
failed precisely the new upstream regression in each project.
The historical repairs passed their own test files.

| Task | Original programs | New program | Upstream | Additional observations |
| --- | --- | --- | --- | --- |
| Django 14034 | 17 failed | `7cfb0f17` | 13/13 twice | 7/7 twice |
| SymPy 12489 | 12 failed, 3 could not load | `37684cce` and `5fb4f595` | 10/10 twice each | 2,544/2,544 twice each |

The [Django fixture](fixtures/receiver_widgets.py.in) came from a separate
agent before selection. It rejected the unchanged project on five of
seven checks and accepted the historical repair. The new program
transfers a per-child condition into rendering. Editing validation alone
never repaired those HTML outputs in our pool. The three indeterminate
SymPy submissions raised `ValueError` before the tests ran. Do not count
them as test failures or infer an all-failed SymPy pool.

The [SymPy list check](fixtures/receiver_panel.py) uses all permutations
of one through four elements and two levels of subclassing. The base
reported an unexpected class 1,630 times. The historical repair raised
`TypeError` on 66 copy operations. The two proposals satisfied these
additional observations. This task-specific comparison includes a
requirement broader than the upstream regression. It leaves unchecked
other inputs, application-defined overrides and performance.

A second archive reader projected the target files even from larger
patches. It compared 27 SymPy submissions and 25 Django submissions,
including duplicate versions. None matched a nominated program by
bytes or parsed syntax over the declared paths. The remaining
submissions were unavailable for that comparison. We make no claim
about implementations outside the examined archives.

The most important control is the base-only rule. It produced exactly
the same primary answer on each task. The submissions motivated a useful
hypothesis during development, but removing them from those rewrites
did not change the answer. These generators remain benchmark code.

### Work charged

Each comparison paid for the pinned inputs and all its attempts.
The rule arms pay the full shared design and preparation cost even
when the program was also selected by another rule. Reused executions
are charged in full to each method that requested them. Times below
are seconds, wall / CPU. None include the original agents' unreported
inference costs or development labor.

| Method | SymPy attempts after inputs | SymPy cost | Django attempts after inputs | Django cost |
| --- | ---: | ---: | ---: | ---: |
| Select an original | 0 | 651.71 / 44.79 | 0 | 291.17 / 22.40 |
| Whole | 8 | 980.11 / 65.19 | 8 | 413.38 / 29.64 |
| Adaptive | 8 | 996.20 / 67.58 | 8 | 445.32 / 30.80 |
| Paired | 8 | 738.75 / 63.52 | 8 | 360.66 / 27.62 |
| Primary rule | 1 | 753.14 / 48.70 | 1 | 310.34 / 25.61 |
| Separate grade of all controls and nominees | 21 trees | 2,011.94 / 96.18 | 21 trees | 1,824.74 / 120.27 |

The comparison methods nominated nothing. The ordinary adaptive bests
were 18 of 31 checks in SymPy and 10 of 15 in Django. All 12 SymPy
control strategies encountered at least one unavailable program. On
Django, seven strategies encountered an unavailable program, four
reached their budget and one had no proposal. The source-free recount
prints the charges for every method, including rejected and incomplete
attempts. Summing distinct public measurements across the policies
gives 1,665.61 / 201.47 for SymPy and 969.49 / 70.31 for Django, before
the shared setup and planner costs. The elapsed charges came from a
busy host. Earlier in-memory diagnostic replays are separate from this
clean-checkout measurement. No dollars are imputed for machine time.

### Reproduce

Use `python3 -B -m bench.verify_receivers` and
`python3 -B -m bench.verify_receiver_grade` offline. For a native
rerun, follow [the environment guide](README.md#reproduce) and review
[execution boundaries](../SECURITY.md). The original versions were
Python 3.14.7 for planning, 3.11.15 for Django and 3.9.6 for SymPy.
Set `MOSAIC_BENCH_PYTHON` and `MOSAIC_LEGACY_PYTHON` accordingly.
Use a fresh data directory. The preparation step downloads and applies
archived text. Review the proposed patches before executing them in
an isolated environment. The grading step reads the upstream changes.

```sh
python3 -B -m bench.receiver_pool prepare 12489 --fetch
python3 -B -m bench.receiver_pool prepare 14034 --fetch
# Review work/receivers/<case>/review first.
for id in 12489 14034
do
  python3 -B -m bench.receiver_pool measure "$id" || exit 1
  python3 -B -m bench.receiver_search "$id" || exit 1
done
python3 -B -m bench.receiver_lift prepare
# Review work/receivers/<case>/lift before the next step.
python3 -B -m bench.receiver_lift measure
python3 -B -m bench.receiver_grade 14034
python3 -B -m bench.receiver_grade 12489
python3 -B -m bench.verify_receiver_grade --pack work/receivers --grades work/regraded.json.gz --compare work
```

New measurements have different timings, so the public record digest
changes. The grading script takes its nominees from the published record
and requires their exact tree and Git patch identities to match. Private
logs and archived sources stay out of the repository. The scripts for
this study make no model calls.
