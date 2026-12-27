# Controlled mechanism study

This is a second experiment. It tests recovery, learning and total local cost in
a setting where every original search is measurable. It uses real functions
with injected faults and independent deterministic repair programs. These
programs have no language model and the issues are artificial.

Before measuring held-out repositories, freeze the kernel manifest, this
design, the search implementation and a policy fitted on the development
set. Develop on Arrow, Click and Boltons. Hold out Python Humanize and
More Itertools, including both of its functions. Use 24 seeded episodes
per function. Count repeated fault sets and report both episodes and unique
tasks. There is no selection for recoverability. Stratify passing originals
and retain every failed search. Keep generated inputs and return values
out of the policy artifact.

Take at most one reversible operator or integer change per line and keep up
to ten sites with observable single-mutation effects. Select three or four
of these as faults. Use differential tests against the unmodified function.
Generate one search set and a second set with disjoint input tuples.
Mutations never edit test code. The agents see the corrupted function, the
sites, and feedback from their own subset of search checks. They do not
receive the reference or its mutation mask. A local greedy walk and a
walk accepting some neutral moves each run twice, independently. Preserve
abandoned candidates. These are sensitivity tests of the algorithm, not
estimates of typical model behavior.

Compare selection, whole unions, sparse-first, greedy, evolutionary, seeded
random, frozen, adaptive, adaptive on just terminal states and the transferred
policy. Match the cap of eight additional tree queries and report first hits
at smaller caps. Also compare an additive per-edit ranking. A valid new
recovery must pass the search checks and the untouched differential inputs,
differ from all observed trees, and have no passing original including
abandoned states. Report overfitting and exact restoration separately.

Use paired per-episode outcomes. Count every generation attempt and measure
full per-strategy CPU and wall time including pool construction, checking and
failed searches. Training overhead belongs in policy comparisons. The only
billable inference cost in this experiment is zero. CPU is a resource.

## Second experiment

The original transfer set was opened after training. Both global additive
effects and greedy neighbors beat the first adaptive planner there. That
set is now diagnostic. The revision prioritizes counterfactual changes
observed between two trees that differ at one site. A site earns credit
for improvements still needed by the current candidate and loses credit
for breaking a check that already passes. Try this when at least half the
sites have such observations and there are no structural collisions.
First try a signed composition if every check has already passed somewhere.
For nested edits prioritize small, parseable inversions. Keep the first
study's outcomes and publish any regression.

Fit again on the original three development functions. The next evaluation
uses 24 episodes per function, seeds 9900 through 9923, on six other
functions from dateutil, Werkzeug, python-slugify and CPython. Only site
counts and the unmodified positive controls were inspected on these functions
before the freeze. Three functions share a color-conversion module. They
cannot be treated as three independent repositories. Include the pure
matched-neighbor strategy, the original style of signed search and the fixed
main-effects ranking. Count trials and distinct fault sets. Keep all
outcomes, including cases with no room for improvement and cases with
a correct intermediate. Analyze the effect of learning separately from
the effect of the updated search.
