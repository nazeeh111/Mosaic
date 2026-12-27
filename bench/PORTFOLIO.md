# Should a failed agent get another try?

## Design locked before fitting or scoring the policies

Use the [25 December export](https://github.com/garrytan/g-harness-evals/releases/tag/all-runs-v1)
of g-harness-evals. The data dictionary, study reports, aggregate findings,
group sizes, schema, missingness, warning types and one trial's field names
were visible when choosing this design. It is a retrospective policy replay,
not a blind competition, new model evaluation or code-recovery trial.

* Primary panel is the July 2026 SWE-rebench portion of [the November
  frontier study](https://github.com/garrytan/g-harness-evals/blob/all-runs-v1/docs/benchmarks/2026-11-16-frontier-shootout/README.md).
  These are 107 issues across 64 GitHub repositories, each with five
  model configurations in Pi and two attempts per configuration.
* Keep the 52 Terminal-Bench development tasks in that same study in a
  separate panel with 35 configurations and three attempts each. Also
  report separate [Neon](https://github.com/garrytan/g-harness-evals/blob/all-runs-v1/docs/benchmarks/2026-12-gemini-neon-scoreboard/report.md)
  and [Astra](https://github.com/garrytan/g-harness-evals/blob/all-runs-v1/docs/benchmarks/2026-12-gpt-6.3-astra-scoreboard/report.md)
  panels. Exclude the 156 Astra Codex runs flagged for fallback settings
  from the latter comparison. These panels share tasks. Never pool them.
* Use all counted rows of each included setup. Retain the setup, model
  and harness mapping. Verify complete attempt blocks, unique keys and
  numeric cost, requests and time. Report any data defects.
* Primary success requires an unflagged recorded pass and normal completion.
  Timeouts, provider failures, unscored trials and corrected or suspect
  answers give no verified completion. Every reached attempt incurs its
  reported model cost and seconds. Separately score a sensitivity panel
  under the export's own pass flag, again retaining unresolved attempts as
  no completion. Show extra outstanding cost reservations separately.
  A reservation is an upper bound on missing prices, never an invoice.

## Outcome

Minimize mean recorded model USD plus $0.002 per elapsed second and $10
per unresolved issue. Both coefficients are stated preferences, not billing.
For sensitivity, refit at $2 and $50 per miss with the same time coefficient
and at $10 without a time penalty. A policy can run at most two attempts
and always stops on verified success. Test the primary contrast of a
duration-dependent second choice against the learned fixed pair including
retries and stopping. Retain the fixed plan as the operational default if
the primary contrast is inconclusive or favors it.

The replay estimates **fresh independent attempts**. Each time a policy
uses a configuration, draw uniformly from its remaining attempts for the
same issue, without replacement. Different configurations draw separately.
Average exactly over these draws. Fractional expected solve counts, calls,
cost and latency are appropriate. No policy gets a hidden grade before
deciding to run an attempt. The first failed attempt can reveal its duration.
A second attempt starts from the original task, with no imported state.

Use five folds determined by the SHA-256 of the UTF-8 **repository**
modulo five on SWE-rebench and the task ID modulo five on Terminal-Bench.
Train only on the other groups in the same panel. The November and
December panels use no cross-study training. Compare

* the training fold's highest success single setup and its repeated use,
* the two highest success setups in order and a cheap-first escalation,
* the best single by training objective,
* the best fixed policy forbidding a repeated setup,
* the best fixed policy allowing a repeat, a switch or stopping,
* the same first decision with a conditional continuation. Split failed
  training attempts of the selected first setup at the median duration.
  Estimate the second action's gain on the appropriate side. Shrink that
  estimate toward its unconditional gain after first failure using eight
  training failure equivalents. Permit stopping on either side.

The empirical objective estimates must charge both attempts when reached.
When first and second use the same setup, the second attempt cannot be
the same recorded run. Ties prefer fewer calls and then lexical order.
Solve-rate ties for the baselines prefer lower mean model cost. Report
solves, misses, conditional recovery, failed attempts, dollars including
misses, reservations, sequential seconds and request counts. Measure
local planning time separately. Include a percentile interval for paired
objective differences from 5,000 resamples of the held-out groups, with
replacement and without refitting, seed 31337. Only the primary contrast
is confirmatory within this replay. All other contrasts are descriptive.

The archive has no jobs run under Mosaic. Reported durations can include
grader or setup time. Replay assumes the same runs would be available in a
different order and ignores queueing and concurrency. Shared incidents,
memorization, exposure to later project versions and the reliability of
the original grades bound the conclusions. Cross-check the primary trial
records against the pinned source shards independently of the optimizer.
