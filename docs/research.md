# Research position

Evidence reviewed through 1 January 2027. Most recent papers below are
preprints. Their reported results come from different experiments. They
are design inputs here, never head-to-head Mosaic scores.

## What can an inexpensive worker contribute?

[PriDe](https://arxiv.org/abs/2309.03882) studies a tendency to favor
particular option identifiers. [Guided Permutation Scoring](https://aclanthology.org/2026.findings-emnlp.1290/)
studies how to order options at inference time. In the
[constrained edit trial](../bench/CHOICES.md), comparing with the cheapest
positional rule was decisive. Every chosen edit was predictable without
the model. The discarded implementations still helped the repair search.
The next question is whether several workers can divide the experiments
to expose more usable changes with fewer checks.

## Which evidence should change a decision?

[Same Agent, Same Task, Different Outcome](https://arxiv.org/abs/2612.47484)
separates a pool containing a correct fix from actually choosing it.
Its archived judgments let us [freeze a selector](../bench/VARIANCE.md)
and test whether another configuration gives useful evidence. A large
development difference disappeared on transfer. Even the cheaper rule
of matching whole lines did better than the proposed one there. Keep
this signal away from acceptance and default scheduling.

[SWE-Xplorer](https://arxiv.org/abs/2612.44936) combines paths that
reach the same code state. A practical distinction in Mosaic is that
code identity can share measured behavior while a trace still needs its
own provenance, ordering and cost. [S-Code](https://arxiv.org/abs/2612.07455)
distills successful repairs for later use. A failed experiment can also
have transferable value if it rules out a specific combination under
a known test contract. Its scope must travel with it.

[TEX](https://arxiv.org/abs/2610.27290) cross-executes agent tests
against patches. [SWEPatchTest](https://arxiv.org/abs/2610.18004)
investigates whether tests distinguish correct and incorrect alternatives.
These are separate questions from whether a patch reproduces the expected
change on one example. [Work on completion claims](https://arxiv.org/abs/2612.44815)
also separates an agent's report from evidence that justifies closing
a task. A reused test can direct search. A later independent check is
still necessary to measure generalization.

## What already exists

[A Single Patch Is Not Enough](https://arxiv.org/html/2607.01597v1) is
the most direct prior work I found. PatchFusion groups submitted repairs
by file and token overlap, selects a representative and can rebuild it
from recurring edits without executing tests at decision time. Its
motivating example is **Django 14315**, also a development case here. The
paper uses a different pool. Counting that example as a discovery of a new
task, claiming the first deterministic fusion, or comparing our number of
recoveries to its leaderboard score would be misleading. The repeated
support arm in this repository tests a limited idea from the paper. It
omits the neighborhood vote, representative routing and scope guards. It
is not a reproduction of PatchFusion.

[Population-based semantic repair](https://arxiv.org/abs/2604.02134)
studies complementary partial fixes with LLM-guided evolution.
[ARJA](https://arxiv.org/abs/1712.07804) searches a population of program
edits using multi-objective genetic programming. Earlier work also used
[semantic code search](https://clairelegoues.com/assets/papers/ke15ase.pdf)
to find candidate repairs. [SWE-Replay](https://arxiv.org/abs/2601.22129)
studies reuse during test-time scaling. Repair, edit reuse, populations,
checkpointing and test-guided search each have substantial precedent.

The narrower contribution to test here is an executable procedure for
**retaining contrary evidence**. Given earlier failures, it can nominate
an absence, undo a shared sub-edit inside a larger alternative, exchange
conditions and actions across conflicting implementations, and require a
physical replay of the resulting bytes. If the search ends without an
answer, the same observations give both a nearest executable witness
and a separately checkable incompatibility. The [algorithm](algorithm.md)
specifies which statements are exact. The combination is a research
hypothesis. A literature search cannot establish priority.

## What changed the design

| Research | Concrete decision |
| --- | --- |
| [Harness²](https://arxiv.org/abs/2610.14224) and [implementation](https://github.com/google-research/harness2) | Separate adaptation during a task from learning across tasks. Mosaic specializes in the case with executable behavioral checks. |
| [Test-Time Harness Evolution](https://arxiv.org/abs/2607.08124), [RiseHarness](https://arxiv.org/abs/2610.27435) and [behavioral rubrics](https://arxiv.org/abs/2612.33053) | Preserve actions, observed outcomes and behavioral requirements as distinct objects. A previous attempt can change a proposal but cannot change a verdict. |
| [HarnessFlow](https://arxiv.org/abs/2611.06254) and [Doc2Harness](https://arxiv.org/abs/2610.20344) | Bound optimization cost and exercise the actual consumer. A generated configuration is only useful after it works in a real checkout. |
| [TransHarness](https://arxiv.org/abs/2611.33757), [Self-HPO](https://arxiv.org/abs/2610.22791) and [Pairing Matters](https://arxiv.org/abs/2610.32131) | Retain a frozen transfer split and pin model and tool identities. Revalidate an ordering when a model or distribution changes. |
| [HarnessTax](https://arxiv.org/abs/2612.05657) and [When Does the Harness Matter?](https://arxiv.org/abs/2612.36303) | Charge elapsed time, failed searches, evaluations and reported inference expense separately. Avoid always-on context and keep the recovery process independent of any provider SDK. |
| [Semantic coordination](https://arxiv.org/abs/2609.25396) | Retest the merged tree. Passing tests on two isolated trees cannot establish success of a merge. |
| [Adaptive test selection and refinement](https://arxiv.org/abs/2612.37932) | Expose insufficient checks. Preserve the original decision and start a new search contract after a rejection. Label reused feedback as development. |
| [FrugalGPT](https://arxiv.org/abs/2305.05176) and [CodeRescue](https://arxiv.org/abs/2607.19338) | Account for joint outcomes after failures. Compare with a learned fixed sequence and allow stopping. Our expected-cost router has no conformal spending guarantee. |

[Patch-Conditioned Regression Recovery](https://arxiv.org/abs/2612.41320)
studies agents asked to retain an already successful fix while repairing
a regression. It distinguishes recovery from a particular intermediate
state from success on the original issue. The [Mosaic audit](../bench/REGRESSION_STATES.md)
uses a different archive and a deterministic [edit transfer](../bench/EXPOSURE.md)
on calibrated states. It pays for two-sided execution data and has no
new source text available when neither version contains the missing
behavior. The paper's recovery rates do not serve as a baseline here.

## How much can a failed task teach?

[Harness²](https://arxiv.org/html/2610.14224v1) from Google Cloud AI
Research and Northwestern separates adaptation on one task from
improvements accumulated across tasks. The [implementation](https://github.com/google-research/harness2)
and its propose, probe and compose cycle suggest a useful split here.
For the current issue, run competing programs and check their joint
effect. For later issues, save a directional comparison only when both
programs were measured, differ in a single edit and one improves the
observed checks without a loss. A search that never produces a complete
repair can still supply such evidence. Mosaic's adaptation assumes an
executable contract and spends no inference on the recovery process.

[Getafix](https://arxiv.org/abs/1902.06111) learns contextual repair
patterns from human fixes. Our first transferable unit is narrower.
It ranks a local alternative to an existing line. [VibeMemBench](https://arxiv.org/abs/2609.23570)
highlights the difference between useful prior knowledge and actual
improvement in repository tasks. We compare the resulting programs
to a line-frequency baseline, charge the failed attempts and measure
how often this evidence could recur. The [controlled gain](../bench/EXPERIENCE.md)
and [rare cross-issue matches](../bench/RECURRENCE.md) support keeping
memory optional. Neither experiment compares current model-backed
harnesses head to head.

[Nopol](https://arxiv.org/abs/1811.04211) localizes condition changes with
tests and uses a constraint solver to produce predicates.
[TBar](https://arxiv.org/abs/1903.08409) studies a library of repair
patterns and the role of donor retrieval. In the
[guard experiment](../bench/GUARDS.md) two failed edits supply a
condition and its location. The question is how much work the new
condition should suppress. Changing only a default assignment can
preserve a calculation that a broad early return would skip.

A preference can also come from the scale of a failed observation.
[Prophet](https://people.csail.mit.edu/rinard/paper/popl16.pdf)
learns from successful human changes. Mosaic's [transfer study](../bench/DISTANCE.md)
instead measured what happened when a single observed edit changed
a failed test's output. The signal improved early nominations on
controlled tasks. Voting by which workers retained each change failed
to improve on direct comparisons. We keep the original Boolean checks
as the sole basis for success.

[Delta debugging](https://www.st.cs.uni-saarland.de/dd/ddusage.php3)
suggests isolating a small difference between executions. A constrained
version works on the evidence Mosaic already has. Allow the starting
program to vary as long as its entire test result matches the worker's
current witness. Compare it with programs that gain a particular check
at the least measured loss. [Replaying both ends](../bench/HANDOFF.md#isolate-a-change)
can expose one change hidden inside a longer diff. Equal results on
these tests do not imply interchangeable behavior on other inputs.

[Harness Transferability](https://arxiv.org/abs/2612.33451) distinguishes
transferring a frozen system from adapting it on the target. In the
[locating trial](../bench/LOCATING.md), only the random seeds are new.
[What Resolve Rate Hides](https://arxiv.org/abs/2607.06184) highlights
the workflow that precedes the final patch. In the [Git replay](../bench/HISTORY.md)
we compared individual histories and decisions. A flat success label
would have hidden the exact point at which two searches diverged.

## Can one assertion carry more than a verdict?

[Test case purification](https://arxiv.org/abs/1409.3176) and
[PYURIFY](https://conf.researchr.org/details/fse-2026/fse-2026-demonstrations/35/PYURIFY-Purifying-Python-Tests-for-Precise-Fault-Localization)
study how to isolate separate assertions for fault localization. Mosaic
uses positions **within one failed equality** to choose a program to try.
It keeps the test's control flow and checks the full result. The
[parallel splitting rule](algorithm.md#one-equality-many-positions)
borrows the idea of sharing experiments across unknowns. It needs
independent effects for its bound. The [transfer comparison](../bench/RECORDS.md)
also tests overlapping effects and a stronger, manually separated checker.

[Which Failure Does an Intervention Repair?](https://arxiv.org/abs/2611.29290)
motivates distinguishing a failure to observe progress from a shortage
of candidate edits. [CLS-RSI](https://arxiv.org/abs/2612.35114) separates
local corrections from promotion after further testing. We retain
negative changes in paired trials and keep cross-task training optional.
These are design influences. The measurements here use different tasks
and do not establish a performance comparison with those systems.

[Refazer](https://www.microsoft.com/en-us/research/publication/learning-syntactic-program-transformations-examples/)
learns transformations from examples, including repeated edits inside
a project. Our [Django trial](../bench/SELECTED.md) asks whether two
versions with conflicting results can motivate an additional use of a
shared edit. A same-callee control succeeded without that conflict.
This leaves the value of the additional evidence open.

## Borrowing tools from other fields

* **Diagnostic reasoning.** [Minimal hitting set enumeration](https://arxiv.org/abs/1601.02939)
  suggests two dual questions. Which edit literals distinguish one
  passing observation from every failing observation? Which checks
  intersect the failure set of every observed program? Both questions
  use the same small piece of code. As in [prime implicant explanations](https://proceedings.mlr.press/v215/willot23a.html),
  a short explanation can contain negative literals. Here it only
  separates rows in a measured table.
* **Design of experiments.** An edit occurring only alongside another
  edit is hard to credit. Compare paired rows differing at one site
  before using global averages. The transfer from a pair to another
  context is a prediction, especially when changes interact. An earlier
  iteration lost to plain local search. That result motivated the second
  [controlled experiment](../bench/CONTROLLED.md).
* **Combinatorial testing.** [NIST covering arrays](https://math.nist.gov/coveringarrays/coveringarray.html)
  suggest spending queries on unseen interactions. A capped pair reward
  gives the search a way to explore when a required outcome has never
  appeared. The budgeted search does not guarantee pair coverage.
* **Sequential decision making.** The router computes the cost of a
  second attempt only on rows that would actually reach it. This captures
  correlated failures. Reweighting those rows by the price of an observed
  failure was a reasonable hypothesis. The [replay](../bench/ROUTING.md)
  found it more expensive at the main setting with no additional solves.

## Deferred verification

[Regression testing in automated repair](https://www.cs.purdue.edu/homes/lintan/publications/apr-regression-tosem24.pdf)
and [prioritizing tests by modification point](https://www.mdpi.com/2076-3417/10/5/1593)
study reducing patch validation cost. [Sequential diagnosis](https://ijcai.org/proceedings/2016/181)
also asks which measurement to take next. Early stopping after a failure
is familiar. The additional objective here is to prove the nearest
executable witness **and** a minimum incompatible set when the repair
fails. The upper and lower pass sets allow checking both claims against
a partially measured table.

[KiroLean](https://arxiv.org/abs/2612.33911) connects scoped models of a
harness to implementation tests through counterexamples. For Mosaic the
specific risk is claiming a minimum from unexecuted checks. The
[small-table test](../tests/test_certificates.py) tries every completion
of skipped outcomes for three checks on a base and two alternative
programs. The [historical replay](../bench/CERTIFICATES.md) compares
against independent enumeration of check subsets. These are finite
checks. The [argument for matching bounds](algorithm.md#which-checks-can-wait)
specifies the general assumptions.

## Pricing another attempt

The [December release of g-harness-evals](https://github.com/garrytan/g-harness-evals/releases/tag/all-runs-v1)
exposes repeated, matched trials together with cost, duration and corrections.
[The Retry Tax](https://arxiv.org/abs/2611.29133) analyzes how the tasks
remaining after failure are systematically harder. [Reset and Discard](https://arxiv.org/abs/2601.21522)
and [variable-length cascading bandits](https://proceedings.mlr.press/v151/santara22a.html)
motivate treating the stopping point as a decision. Here the question
is whether to pay for a fresh attempt from the same agent, switch agents,
or stop. Within a given issue, if the first draw from a configuration
failed, remove that actual draw before pricing the next one. This uses
all other measured attempts, with one vote per task. The comparison is
an offline expectation over observed records, not a production guarantee.

## What new evidence can travel?

[Delta Residue Attribution](https://arxiv.org/abs/2611.34875) links edits
to their origin and reverts units to measure their role. A merge of
failed attempts raises a further question. Does any contributing unit
remain necessary after the other edits change? The
[standalone reconstruction](../bench/RECONSTRUCTION.md) reruns the result
with each contributing source withdrawn. Its answer is local to one
recipe. A different set of edits may still work.

[Formal concept analysis](https://iccl.inf.tu-dresden.de/w/images/4/49/IntroFCA-RW2019.pdf)
suggests retaining attributes common to all objects with an observed
attribute. Applying that operation to edits across distinct execution
profiles helped formulate a new nomination rule. It
[failed to generalize](../bench/AGREEMENT.md) in our current tests.

[AccMut](https://arxiv.org/abs/1702.06689) shares work between programs
with equivalent states. For general external commands the runtime state
is usually inaccessible. Mosaic can instead reuse a negative observation
when adding conjunctive obligations to an unchanged contract. This needs
no runtime model or guess about whether the new tests would pass.
An [industrial study of intermittent failures](https://arxiv.org/abs/2612.14604)
is a useful warning. A few agreeing confirmations give limited evidence
about a flaky process. Current certifications assume deterministic tests.

## What should adapt after a failure?

[Harnesses That Improve Themselves](https://arxiv.org/abs/2611.22299)
organizes adaptation around context, control, action interfaces and
verification. [Test-Time Harness Evolution](https://arxiv.org/abs/2607.08124)
changes the executable harness during evaluation using model proposals
and judgments. Mosaic's narrower question is which changes follow
from stored programs, traces and measurements under a fixed inference
budget of zero for the recovery step. A person designing a new rule
after seeing failures is development work, separate from this step.

[Interpreting Coding Agents Through Their Behavioral Trajectories](https://arxiv.org/abs/2611.17440)
analyzes traces by action type. [TestGRAD](https://arxiv.org/abs/2610.10242)
seeks tests that help distinguish patches. The [evidence audit](https://arxiv.org/abs/2611.10837)
motivates keeping the authority for each outcome visible. In our
[question study](../bench/OBSERVATIONS.md), an agent can donate an input
without donating its expected output. Reading the original issue supplied
more useful distinctions on the selected task. The small denominator
and overlap with the worker's own input prevent a wider conclusion.

[Test-equivalence classes for program repair](https://arxiv.org/abs/1707.03139)
use runtime values and dependencies to group patches on one test. Mosaic
uses a narrower condition that can be checked across languages. Give the
command only the listed files on top of a fixed commit. A measured
failure then excludes every combination with that same view under
deterministic execution. The [proof](algorithm.md#proving-a-limit-without-running-every-combination)
asks how many failures remain unavoidable. A test that needs an
integrated environment must keep seeing the full candidate.

[Diagnosing State Validity in Agent-Generated Code](https://arxiv.org/abs/2612.05893)
shows how accepted programs can retain the wrong state. A useful second
check can use an implementation with different assumptions. For example,
explicit Python tuples give a small reference for symbolic Cartesian
products. [Type-directed repair](https://www.cs.yale.edu/homes/piskac/papers/2015ReinkingPiskacWinston.pdf)
and [Julia promotion](https://docs.julialang.org/en/v1/manual/conversion-and-promotion/)
supply precedents for combining operations across representations. The
[SymPy experiment](../bench/PROMOTION.md) asks if failed implementations
contain enough evidence to construct such a conversion and use it.

## Changing course within a run

[Self-HPO](https://arxiv.org/abs/2610.22791) alternates harness and
policy optimization. [HarnessFlow](https://arxiv.org/abs/2611.06254)
searches a tree of harness revisions. [BOXBOX](https://arxiv.org/abs/2611.09218)
revises a running harness during performance optimization. These
results motivate an experiment at a smaller scale. Keep the checker
and planner code fixed while the space of plausible explanations
changes inside one run. A worker can [test predictions](agents.md#ask-for-an-experiment)
and get the recombined patch back before it discards its edits.

[NIST's interaction testing work](https://csrc.nist.gov/Projects/automated-combinatorial-testing-for-software/combinatorial-methods-in-testing/interactions-involved-in-software-failures)
and [a study of combinatorial test metrics](https://arxiv.org/abs/2610.02560)
motivate starting with pairs and testing beyond them. Interactions among
input parameters need not correspond to dependencies among source edits.
The [paired experiments](algorithm.md#when-no-attempt-improves-a-single-check)
use established ideas from identifying designs, constraint propagation
and active learning. The empirical question is how much of a failing
program they can reconstruct together within a test budget. Coverage
alone cannot answer it. No priority claim is intended.

The [comparison of fault localization methods](https://arxiv.org/abs/1803.09939)
evaluates several sources of location evidence and their cost. In
Mosaic the question is whether paying for one more trace can reveal
an edit that a failing assertion never reached. [Revisiting failures](../bench/INTERACTIONS.md#what-if-a-check-stops-early)
helped on a controlled panel, with profiling overhead included. A
location visited during a test is a search hint. A change there can
still be irrelevant to the failure.

## Limits on interpretation

Public benchmarks are exposed. OpenAI's [analysis of SWE-bench Verified](https://openai.com/index/why-we-no-longer-evaluate-swe-bench-verified/)
discusses contamination and tests that can reject valid answers. Local
subset tests add their own limitations. Repository history, intervention
choice, issue selection, native dependency substitutions and scoring
boundaries all affect results. The [experiments](../bench/README.md)
separate reconstruction from selection, weak checks from held-out checks,
and oracle reachability from an actual policy.

Useful evidence for a broader claim would include prospective issues
sampled without seeing the pools, current agents run under matched budgets,
diagnostic time and inference cost, independent behavioral judgments and
replication by another team. There is no basis here for a universal ranking
of harnesses or a guarantee about future models.
