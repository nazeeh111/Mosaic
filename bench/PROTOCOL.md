# Mosaic evaluation contract

Established before implementation. The primary question is whether a fixed
pool of unsuccessful work can produce a new passing tree without further
inference. A second question is whether adapting the order of experiments
beats equally budgeted search. These claims require separate evidence.

## Gates

* Start from a pinned, failing base and a reviewed contract with observable
  obligations. Keep at least one independent check outside the search for
  benchmark claims. Require a working positive control and a failing negative
  control. Report broken environments, invalid patches and overrides.
* Replay each eligible input, including intermediates. If any passes in
  isolation, label that case selection or salvage. Count a new solution only
  if its bytes differ from the base and every input, all inputs failed, and
  a fresh checkout plus the exported patch passes independent checks.
  Attribute cross-run solutions separately and check donor necessity when
  practical. Never assume that a union of passing test sets is executable.
* Compare best original (an oracle over individual outcomes), whole-run
  combinations, and competitive edit search with the same candidate
  and evaluation budgets. Include a frozen-policy ablation. Report the
  denominator, wins and losses, exact budgets, attempts, unsuccessful
  searches, timeouts, test calls, wall time, and compute or financial cost.
  Account for the original pool once per method. Mark missing costs unknown.
  Count fresh agent calls separately from model-free recovery.
* Keep historical agent outputs, controlled perturbations of upstream code,
  and toy mechanism tests in separate strata. Do not infer population rates
  or frontier superiority from selected recoverable cases. Freeze the inputs
  and the policies used for a holdout before measuring it. Retain negative
  cases and disclose any post hoc changes.
* When unsolved, verify the residual witness and rerun its command. State the
  universe and whether the result is certified or bounded by observations.
  A timeout or broken checker cannot prove a missing behavior.

## Regression and reliability checks

Require deterministic replay, explicit budgets, structural conflicts,
dependency closure, abandoned work retention, failure diagnostics, a real
Git round trip, no changes to a user's worktree during recovery, and
resumability. Check flaky or broken gates, tampering, path containment and
artifact integrity. Use pass@3 above 90% for repeated capability checks
and pass^3 of 100% for release-critical regressions. A benchmark recovery
rate is a separate measurement. Local execution requires reviewed code
and checks. Security-sensitive deployments require human review.
