# When every submitted check is red

A migration can leave many interfaces half-changed. Neither keeping an
entire patch nor picking the most successful one helps if the base and
all attempts score zero. Can [complementary experiments](../docs/algorithm.md#when-no-attempt-improves-a-single-check)
discover compatible choices without a list of which tests exercise them?

## Protocol before the new trials

The [development example](../examples/migration.py) has 12 CSV fields,
24 edits and two failed patches. It reached its first passing program
after 20 proposals. Interrupting after eight and resuming with 16 more
produced the same 27 measured programs including the base, both inputs
and reduction trials. A separate CSV check enumerated every subset of
fields twice. The test maps and the intended answer in this demo are
known.

On development seeds 394001–394003 a first two-group design missed all
three three-group trials. A prototype tracking interacting requirements
reached 10 of 12 on 394001–394012. Abstract development inputs also used
395000–395011. The file-based method could beat the new design on local
changes. We used these findings to choose what to compare. Keep the
following groups separate.

* Draw from [nine library functions](learned_order_inputs.json) and
  [twelve more utilities](kernels.json). Each original and its eligible
  operator flips are known. Use the same public and reserved examples
  as previous work. Vary the changes, file order and assignment to
  checks. Each public test returns one bit for the conjunction of 48
  examples on every function in its group. Planners see numbered
  results. Only the mapped control receives the assignment.
* Local trials use 12 functions, each with one wrong token. A batch
  corrects the token but makes a different mistake in that function.
  Use seeds 398001 through 398012. Pair trials put 18 functions into
  nine groups of two. Triple trials use six groups of three. Each affected group
  exchanges a nonempty proper subset of wrong functions for the
  remaining ones. Use 399001–399012 and 400001–400012, respectively.
  On 401001–401004 withhold one necessary edit in the first triple.
* Give each of two scripted workers alternating groups. The other
  groups stay at the base. Verify the zero initial scores. These are
  constructed inputs with a known structure. Grouped outcomes hide
  component feedback that a developer able to change the tests could
  expose directly. Do not infer field prevalence or a live agent rate.
* Measure the planner used by `rescue`, its predecessor, earlier
  adaptive search, whole-program unions, evolution and paired effects.
  Also remove the wider rule learner, substitute random complementary
  rows, or remove propagation and the use of forced choices from the
  learner. The mapped control can enumerate the choices within each
  group in parallel and retain a local pass. It uses the earlier search
  if this fails. It has additional information.
* Run the [driver](interaction_study.py) with the same three initial
  evaluations and up to 24 further programs for each policy. Rerun all
  public examples for every request, even when another policy asked
  for the same bytes. Seed each policy with the trial number. Record
  first hits, all misses, CPU and elapsed time including planning.
  Keep input preparation, grading and search separate. No patch
  reduction or command-line startup is included in search time.
* Commit the public record before running the grade. Reconstruct all
  programs and replay all decisions. Compare the base, both submissions
  and each nomination with the original source and run 64 reserved
  examples per function twice. Report exact restoration and reserved
  agreement separately. Success in the primary comparison requires
  both, with no original submission passing. A reserved mismatch by a
  submission is necessary for the independent behavioral result. Keep
  all 40 trials in the report, even if this condition fails.

The source and input families overlap prior experiments. Fresh identifiers
test new arrangements within them. These tasks do not measure any model
provider's performance. Data acquisition, development and CPU time still
cost resources even though the scripts use no inference.

## Public decisions before reserved checks

[The frozen driver](https://github.com/nazeeh111/Mosaic/commit/ae9c905242500fd66dc6e0cf235e02df2c150ea2)
ran in a clean archive on Python 3.14.7. The [record](results/interactions-search.json.gz)
has canonical SHA-256 `5657b9f3301b8fcf34c6e1addd640381c1574341aad53b1f2441a1f814398166`.
It contains 400 decisions on 40 tasks. Rescue proposed 35 solutions, random
complementary trials proposed 33 and the method given the correct map
proposed 36. Removing the use of shared requirements left 24 nominations.
The earlier file-based planner proposed 12, all in the local group.
These counts precede independent checks. Every method missed the four
cases deliberately missing an edit.

## Reserved results

Commit `44db26c` sealed the [public programs](results/interactions-search.json.gz)
locally before the next process ran. GitHub publication was delayed.
[The grade](results/interactions-grade.json.gz) rebuilt every decision.
Every nominated program restored the upstream functions byte for byte and
passed all reserved examples twice. Every input and base failed at least
one reserved comparison. The same grader, test families and sources are
shared. This is independent executable checking within the project.

| Policy | Local / 12 | Pairs / 12 | Triples / 12 | Missing / 4 | Total / 40 | Misses | Programs | Search wall / CPU s | With setup and checks, wall / CPU s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Rescue | 12 | 12 | 11 | 0 | 35 | 5 | 903 | 546.84 / 10.40 | 688.62 / 13.67 |
| Random complementary rows | 12 | 11 | 10 | 0 | 33 | 7 | 923 | 608.41 / 11.75 | 748.11 / 14.98 |
| Without sharing requirements | 12 | 12 | 0 | 0 | 24 | 16 | 927 | 519.51 / 10.45 | 651.43 / 13.52 |
| Pairs only | 12 | 12 | 0 | 0 | 24 | 16 | 927 | 668.63 / 12.84 | 800.54 / 15.91 |
| Earlier file search | 12 | 0 | 0 | 0 | 12 | 28 | 975 | 780.73 / 14.85 | 900.33 / 17.71 |
| Adaptive | 0 | 0 | 0 | 0 | 0 | 40 | 1,080 | 985.47 / 19.36 | 1,099.07 / 22.07 |
| Paired effects | 0 | 0 | 0 | 0 | 0 | 40 | 1,080 | 574.15 / 11.09 | 687.75 / 13.80 |
| Evolution | 0 | 0 | 0 | 0 | 0 | 40 | 1,080 | 552.16 / 10.81 | 665.75 / 13.51 |
| Whole unions | 0 | 0 | 0 | 0 | 0 | 40 | 160 | 92.06 / 2.05 | 205.65 / 4.75 |
| Given the real assignment | 12 | 12 | 12 | 0 | 36 | 4 | 332 | 252.84 / 4.67 | 395.24 / 7.95 |

The most useful difference was on triples. Removing propagation **and**
the step that holds unanimous choices fixed lost all eleven recoveries.
The experiment does not separate those two effects. Random rows were
competitive, so the small difference of two successes is weak evidence
for the specific question design. Triple 400008 eluded every automatic
policy. Supplying the assignment solved it. Every strategy missed the
four tasks with a missing edit.

The budget matters. Rescue solved **zero** at 12 proposals, 10 at 16,
25 at 20 and 35 at 24. Earlier file search solved 11 local cases by
16 and used 183 proposals for all twelve versus 236 for rescue.
The known assignment solved all 36 attainable cases by eight. This
suggests measuring the relevant files directly when tests support it.

Programs include the base and two submissions on each task. The last
column charges each strategy for both setup phases, its own search,
independent checks on the base and submissions, and two passes on its
nominations. It excludes data acquisition, development, offline decision
replay and packaging. Strategies share the measurements for verification.
These are attributed totals, with unusually high contention on the host.
No inference calls or paid workers were used. Machine costs are unpriced.

### Reproduce

Recount all outcomes and charges with just Python.

```sh
python3 -B -m bench.verify_interactions
```

For fresh execution use Python 3.14.7 and a clean checkout at `ae9c905`.
The public function files are pinned in the two source manifests above.
Use `MOSAIC_BENCH_DATA` for a private cache under `learned_order/`
and `kernels/`. The drivers can download missing files. Inspect the
trusted sources and use an isolated environment. Choose new output
paths and keep the search record before running the grade.

```sh
python3 -B -m bench.interaction_study search work/check --public work/choices.json.gz
python3 -B -m bench.interaction_study grade work/check --public work/choices.json.gz --out work/grade.json.gz
```

From the current checkout, pass both files to `bench.verify_interactions`
with `--public` and `--grade`. Wall times, CPU times and file digests
including timing will vary. Compare decisions and verdicts.

## What if a check stops early?

An ordinary check might fail before it calls the second function.
That makes the assignment inferred from the base incomplete. The
[follow-up](trace_study.py) reused the **same 40 arrangements and
known grades** after developing the strategy on earlier cases. It asks
whether traces can supply the information given to the mapped control.

For each named check, run all 48 public examples within one component.
Either evaluate every component in the check, or return at the first
component with any failure. The verdict is identical. In the second
case the next failing program can expose a component absent from the
original trace. Keep every ordinary execution, including repeats
instrumented by the [unittest tracer](../mosaic/unittest_probe.py),
and count every component visited.

Each search observes the base and two inputs. Allow eight new programs
and up to four additional profiles in this fixture. Give the untraced
method 12 new programs. One ablation permits only the base profile
and keeps the same eight-proposal limit. Unused profiles do not increase
the proposal limit. These are in-process measurements, excluding source
preparation, patch reduction, final CLI confirmations and reserved grading.

| Execution and planner | Recovered / 40 | Misses | Ordinary programs | Profiles | Component evaluations | Wall / CPU s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Run every component and trace | 36 | 4 | 268 | 40 | 5,112 | 164.42 / 3.79 |
| Stop early and trace again | 36 | 4 | 234 | 84 | 4,104 | 207.43 / 4.12 |
| Stop early and trace only the base | 12 | 28 | 368 | 40 | 4,896 | 229.38 / 4.50 |
| Stop early without tracing | 0 | 40 | 600 | 0 | 7,055 | 292.15 / 5.62 |

All 36 solutions matched the earlier verified original trees, including
triple 400008. Tracing just the base recovered only the 12 local cases.
All strategies missed every case with an unavailable edit. The untraced
method previously reached 35 after allowing up to 24 proposals. The
zero here is a small-budget result. Stopping early reduced component
executions but increased the number of expensive trace passes. CPU and
elapsed time are reported separately because of heavy host contention.

Each group here has disjoint source files. A real program can share
helpers, hide effects during imports, or use code in another process.
The test that [reproduces a two-step failure](../tests/test_trace_map.py)
also uses a single module and real CLI executions with unittest and
pytest. It provides a functional check, not independent field evidence.

The first run stopped when the benchmark's source allowlist omitted
the unchanged function in the first missing-edit trial. We amended
the allowlist to include pinned base files, retained the twelve completed
local trials and continued. A host interruption after the eleventh pair
also used saved trials. The [record](results/trace-study.json.gz)
preserves all 160 final decisions. A fresh replay matched every program
digest, verdict, choice, profile count and component count. The verifier
checks the order of
observations, budgets, consistent verdicts and exact matches to earlier
reserved grades. It cannot establish the cause of a failure.

```sh
python3 -B -m bench.trace_study
```

To execute the trials, prepare the same source cache as above and
run `python3 -B -m bench.trace_study --replay work/traces` from the
current checkout. Use a new directory for an independent run.
