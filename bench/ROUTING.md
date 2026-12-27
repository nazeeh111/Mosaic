# Costed routing replay

## Scope and frozen question

Given a fixed execution history and a user-supplied value for a successful
issue, how should the harness choose and stop trying independent agents?
Keep the question separate from editing patches. An unresolved call is
useful training evidence even when its code is unavailable.

The public archive is the SWE-bench experiments repository, rev
`40f164d5b8f1d249bf95a6df8b74b577fd8e519d`. Use every February 2026
mini-SWE-agent v2 submission with a complete per-instance JSON matrix at
this revision. Twelve models each have 500 entries reporting outcome,
cost and API calls. The Codex-specific entry lacks that JSON. The later
September entry uses a different harness version and lacks cost fields.

Before comparison, drop issue rows with nonpositive or nonfinite cost,
invalid outcome, or absent calls for any arm. Exclude the ten previously
examined issues in the recovery study and the three Astropy IDs displayed
while examining the archive format (12907, 13033 and 13236). Count and
publish exclusions. Split remaining issues into five folds using SHA-256 of
the UTF-8 instance identifier modulo five. Fit only to other folds. No
per-issue prices, success flags or calls from a held-out row may influence
the route until the corresponding action has been selected. The repository
name is available. Calls in one table row are assumed reusable in a
different order. No new model is run.

## Policies

Start from the cheapest model on the training fold by mean recorded cost.
Compare stopping there with trying one or two more distinct agents. Every
strategy stops on success. Include the initial failed attempt in costs.
The additional baselines are a single highest training success model (no
forced first step), the two best remaining training success models after
the cheap first attempt, the training-optimal fixed order up to two
additional agents, and the same conditional planner using repository but
without expenditure information. Report an oracle for reachability only.

Minimize reported total model dollars plus a stated loss for each
unresolved issue. The primary loss is $2 per issue, with $0.50 and $10
as sensitivity analyses. It is a preference parameter, never an invoice.
The fixed planner evaluates all ordered continuations including stopping.
The dynamic version reweights training rows by the known repository and
observed spend of already failed attempts. Replan after each failure.
For a repository seen n times among N surviving rows, give each local row
an extra weight of N / (n + 20). Multiply by the ratio of the lower to
the higher cost for each matched prior attempt, with a floor of 0.05.
An unpriced failure contributes only its outcome. No future spending is
known to the planner. Resolve ties deterministically, favoring stopping.
Do not treat a cap on attempts or an expected price as a live spending cap.

## Reporting

The primary comparison is dynamic versus optimal fixed on mean penalized
loss at $2. Report 95% paired bootstrap intervals resampling issues with
seed 31337 and 5,000 samples, without refitting. Also report the fraction
recovered conditional on a failed first attempt, overall solves and misses,
wins and losses, API calls, cost including misses, cost per success and
number of agent attempts. State any cost-quality tradeoff. The public
table does not contain elapsed model time. Measure routing latency locally
and mark provider latency unavailable. Reported cost fields may be estimates.
The exercise tests conditional reuse of 2026 model results. It cannot
rank contemporary tools or establish that a counterfactual live run
would have the same outcome.

## Data audit amendment

The first protocol run detected one irreconcilable outcome column.
`20260226_mini-v2.0.0_gemini-3-pro-high` reports 69.6 percent in
metadata while zero of 500 per-instance flags are true. Retain that
12-arm run as a diagnostic only. For the corrected report, quarantine
any column with an absent aggregate or whose issue rate disagrees by
more than 0.05 percentage points, then repeat the same exclusions,
folds, loss settings, and comparisons. Do not infer any individual
label from the aggregate. This amendment follows inspection of the
initial results. It is a data quality correction, not a new blind trial.
