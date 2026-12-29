# Which regression checks must the next worker see?

## Development protocol

All ten methods in the [five-issue comparison](REBASE.md) selected the
same public pass on Django 14155. Seven original programs passed the
public checks. Each missed two representation methods in the Django
suite. Two other programs broke the public probe. A missing attribute
and a missing indexing operation are visible in the private diagnostic
logs. Missing observations cannot supply pass or fail bits.

A [study of repair traces](https://www.cs.columbia.edu/~junfeng/papers/apr-agents/)
reports weaknesses in regression selection. [Mutation-guided suite
augmentation](https://arxiv.org/abs/2604.01518) tests whether additional
checks change apparent outcomes. The point here is narrower. After an
observed rejection, can an executable subset of an existing gate keep
all measured false positives from returning? This is a hitting-set
problem, a known method for reducing test suites.

Use the parent at `7fccdb8` and its complete 21-program input list.
Keep every observation, including probe errors. Two ordinary
[commands](fixtures/display.py) check whether a wrapped callable keeps its
bindings in the diagnostic string and whether string fields are quoted.
Both derive from failures we already inspected. Both must reject the
unchanged checkout and accept the upstream fix.

Run [the CLI](contract_study.py) with `certify --refine-to`, requiring
two confirmations of the nomination. A complete rejection should produce
a separate task with the smallest justified set of new commands blocking
every graded public pass that failed this gate. Check cardinality directly
against both single-command alternatives. The solver may only call this
a minimum if the result is proven for this finite table. Do not score
this rejection as a repair.

Run the new task first with historical negative evidence and then without
it, zero new proposals both times. Retain all costs, unsuccessful attempts
and inconsistencies. A smaller contract can admit new errors. A program
that survives it must still face the full regression suite. Keep the
original Django methods and a separate [seven-case challenge](fixtures/resolver.py)
as additional checks. A separate agent designed the challenge with
the issue and original file, then ran the unchanged code before seeing
any submitted or repaired implementation. These are exposed development
cases. No fresh generalization or independent laboratory result follows.

## Result on Django 14155

The [original trial](https://github.com/nazeeh111/Mosaic/tree/901143c706957f43f3ee6b4638a00375d2f924b1)
found one command sufficient to block **all seven false positives**.
Both gate commands actually covered all seven. The tie broke by name.
The public check `bound` looks for relevant information. The different
gate check `gate/bound` requires a wrapped callback's own representation
to appear. The second independent command checks quoting. Both stay
in the original grade, with only the selected command promoted.

Two programs on which the public probe crashed also failed this
independent command. The earlier revision threw away the independent
observations when preparing the child search. Both runs remained
inconclusive. That led to the [new rule](https://github.com/nazeeh111/Mosaic/commit/6a57509e739b1f177b7f3f3860aee1381bf9dd25).
Carry the selected column across to the stronger task **only in rows
with at least one measured failure**. Discard every check from a crashed
public probe. Require a full retest if an unknown could change the
witness or conflict. The base and proposed patch always run in full.
No inference is used.

Here this produced a runnable next task. The nearest observed tree
`8c789676` preserves all six public behaviors and lacks `gate/bound`.
Every possible completion of the two partial rows still leaves at
least one missing behavior per program. A complete program actually
achieved that bound. The single measured example `cd1e7a93` handling
the missing behavior broke callback dispatch and wrapper identity.
The checks `dispatch` and `gate/bound` are individually attainable but
never jointly attained on these 22 observed programs including the
base. Neither incomplete row can change this conclusion. The stored
witness reproduced with the exported Git patch in a new checkout.
The conclusion is about the submitted programs. Another edit could
satisfy all checks. No new patch was proposed in this trial.

### Process counts and latency

| Revision and child setting | Inherited rejections | Child tests | Child wall s | Child CPU s | Measured stages s | Result |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Earlier, fresh | 0 | 39 | 1,588.35 | 123.66 | 4,301.70 | Inconclusive |
| Earlier, reuse | 12 | 27 | 1,141.11 | 95.07 | 3,858.12 | Inconclusive |
| Revised, fresh | 0 | 39 | 1,538.02 | 119.04 | 4,425.69 | Inconclusive |
| Revised, reuse | 21 | 6 | 273.69 | 19.40 | 3,264.21 | Reproduced |

The six processes run the base once and the witness twice, two commands
each. The separate successful reproduction adds two more. The measured
stages include the shared initial setup, selection and audit (834.69 s),
calibration (81.66 or 93.67 s), the full certification and task creation
(1,768.22 or 1,930.86 s), child recovery, audit and any successful
reproduction (103.87 s). The certification tested the base, all 21
inputs and the selected input twice more with two commands each.
Original generation time and price are unavailable. Worker CPU for the
initial selection was not recorded. These timings reflect heavy host
contention. They are descriptive measurements on one exposed task.

The first certification setup stopped on a public and gate name collision.
After resolving it, an interrupted certification produced no receipt and was
rerun. The wrapper also tried to reproduce an inconclusive result after each
fresh run sequence. Both attempts refused to dispatch and had no measured
execution cost in the wrapper. The earlier fresh comparison then completed
using the saved calibration, report and original CLI. Those partial attempts
have unknown cost and are outside the table. Newer clients provide
[diagnostic rechecks](../docs/usage.md#5-handle-an-unsuccessful-search)
separately from worker handoffs.

### Independent check

[The records](results/refinement.json.gz) contain public and gate outcomes,
the two partial rows, all command counts, elapsed times and the successful
reproduction. [The verifier](verify_refinement.py) uses standard-library
enumeration to prove the observed bounds. It imports no Mosaic solver.

```sh
python3 -B -m bench.verify_refinement
python3 -B -m unittest discover -s tests -p test_refinement_records.py
```

For native replay prepare the [five-case inputs](REBASE.md#reproduce).
Keep absolute paths, interpreter and PATH stable throughout. In the
historic run the parent driver was `bench.fresh_cli.trial` at `7fccdb8`,
also used by the current wrapper. Use a fresh directory. A single current
checkout can reproduce the revised behavior. The following comparison
uses the earlier and revised CLIs with the wrapper from `0ccd0a7` to
skip invalid handoffs. In each dedicated checkout put a copy of the
current `bench/contract_study.py` alongside the historical sources.
Run the parent once, then the second command with the `901143c` CLI
and the third with `6a57509`. Run the last command on current main.

```sh
python3 -B -m bench.contract_study parent --parent "$MOSAIC_BENCH_DATA/parent"
python3 -B -m bench.contract_study refine --parent "$MOSAIC_BENCH_DATA/parent" \
  --out "$MOSAIC_BENCH_DATA/earlier"
python3 -B -m bench.contract_study refine --parent "$MOSAIC_BENCH_DATA/parent" \
  --out "$MOSAIC_BENCH_DATA/joined"
python3 -B -m bench.verify_refinement --parent "$MOSAIC_BENCH_DATA/parent" \
  --earlier "$MOSAIC_BENCH_DATA/earlier" --joined "$MOSAIC_BENCH_DATA/joined" \
  --file "$MOSAIC_BENCH_DATA/rechecked.json.gz"
```
