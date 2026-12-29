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
