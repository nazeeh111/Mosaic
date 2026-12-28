# Can a check teach a different check how to pass?

## Motivation and scope

No input or search arm solved the first four scored cases in the
[twelve-issue study](PARTIAL.md). On each one there is a test that **no
observed input passes**. Moving the best implementation of that test
between programs is then impossible.

Django 13406 suggests a different experiment. Inside one failed
submission, the check for one query operation and the check for a
related operation visit different assignments to the same attribute.
One operation now passes. The other still fails. Can the successful
operation supply the right-hand side for its counterpart?

The experiment is a follow-up with no change to the original scores.
We inspected the submitted edits, added test lines and some line
coverage for 11820, 13406, 13512 and 15563, including the proposed
correspondence on 13406. These four are development data. Calibration
and some search progress on other cases were already visible. All
twelve assignments, including unusable ones and abstentions, remain
in the report. This is exploratory.

## Fixed comparison

1. Reuse the sealed public verdicts for the base and each input. Pick
   the input that passes the most target checks, breaking ties by the
   number improved over the base and then by original input order.
   Abstain on a public pass, no improved check, no remaining check
   missed by every input, or no matching assignment pair. Unknowns
   provide no evidence of a pass or failure. Do not infer impossibility.
2. In the selected Python changes, look for assignments with the same
   syntactic target in the same enclosing class and file. Both sites
   must have been edited. Permit simple names, attribute chains and
   Boolean or null constants on the right. Copy a single complete
   expression across sites, with no renaming or generated literals.
   The scope is the frozen set of editable files. An attribute can still
   mean something different on the other path.
3. Compare a structural rule using all such directed transfers against a
   rule using one additional public profile of the selected input.
   The source must have a newly passing hit with no failing hit.
   The destination must have a hit from an uncovered test and no green
   hit. Require profile agreement with the ordinary verdicts. Order by
   the number of supporting checks, then source proximity, file and
   lexical location. Keep the same static tie order with no profile.
4. Try at most four new distinct trees per rule. Stop at the first public
   pass. Save both decisions before running any new full-suite grades.
   Reapply with Git and require a second fresh execution on acceptance.
   Charge probes, profiles, grades and failures per arm, including
   inherited work. A new recovery requires every original input to have
   a concrete failure on the full suite. A missing grade stays missing.
   No inference during recovery.
5. For any success on 13406, compare against a separate SQLite exercise
   including multiple row shapes, several ways of projecting a query,
   and both direct and serialized forms. Test the actual instance methods
   in the pinned framework. Report mismatches and retain the original
   contract grade.

[Sydit](https://www.microsoft.com/en-us/research/wp-content/uploads/2016/02/sydit-pldi-2011.pdf)
derives transformations from sample edits. [Getafix](https://arxiv.org/abs/1902.06111)
learns repair patterns from historical fixes. [Semantic evolution](https://arxiv.org/abs/2604.02134)
uses models to work across candidate families. The narrow question here
is whether **a failed implementation can provide both sides of its own
example** and whether the execution split is useful beyond the static
match. Reusing expressions and learning from examples have long histories.
No claim of priority or general superiority follows from this trial.

## One patch for a behavior no donor covered

On [Django 13406](https://github.com/django/django/pull/13406),
serializing a query could lose the shape of its results. The
[September submission](https://github.com/SWE-bench/20260901_mini-v2.4.2_gemini-3-5-flash/tree/2f6637a2557da1f7b5f2b583ab7090a077bbeed2/logs/django__django-13406)
fixed one way of requesting dictionaries. A neighboring operation,
`values_list()`, still failed after restoring the query.

The successful check visited a write to the stored iterator choice
on line 840 of the submitted `django/db/models/query.py`. The failing
one visited another write to the same attribute on line 873. Mosaic
copied the first expression to the second location. This changes the
stored choice, leaving ordinary list queries alone. The resulting
program differed from all seven distinct inputs.

All seven distinct inputs failed the full 35-test contract. The first
profiled proposal passed all three search checks, then all 35 in two
fresh processes. These 35 include the original three. The four nearest
structural transfers all missed at least one search check. The seven
strategies in the original trial also missed. This is a known development
case. Its role in designing the rule precludes treating it as a new
blind win.

| Method on 13406 | New programs | Full acceptance | Test processes | Test wall seconds | Child CPU seconds |
| --- | ---: | --- | ---: | ---: | ---: |
| Adaptive | 8 | No | 24 | 1,678.52 | 65.21 |
| Paired | 8 | No | 24 | 1,646.11 | 64.91 |
| Additive | 8 | No | 24 | 1,588.55 | 64.77 |
| Crossover and mutation | 8 | No | 24 | 1,619.33 | 66.00 |
| Random | 8 | No | 24 | 1,514.32 | 63.55 |
| Consensus | 0 | No | 16 | 1,042.05 | 42.83 |
| Transfer between versions | 0 | No | 24 | 1,631.73 | 65.21 |
| Assignment, structure only | 4 | No | 20 | 1,278.32 | 50.74 |
| Assignment, profiled | 1 | Yes | 20 | 1,295.53 | 51.90 |

Test charges include originals, profiling, failed proposals, grades and
repeated validation, counting shared runs for every arm that used them.
The first seven rows use the previous eight-proposal limit. The last
two have four. The assignment comparison used 99.8 additional seconds
to prepare both sets of candidates together. The previous planners
used 46.8 to 67.9 seconds apiece. Wall times varied under host load.
Generation of the September submission used 66 reported calls over
217.9 observed seconds. The old submissions' generation time and total
dollar cost are unknown. Recovery made zero model calls.

### What was different from the historical fix?

The [additional exercise](query_grid.py) creates four rows including
a duplicate, an empty string and non-ASCII text. It combines ten
result shapes, five operations, three filters and three ways to
retrieve results. Only data created in that invocation is deserialized.
The first reference attempt stopped on an unhandled pickling error.
The completed runs report that error separately. Their six measured
processes cost 238.7 wall seconds and 8.52 CPU seconds. Timing of the
initial failed setup was unavailable.

The recovered program and the historical fix differed in **15 of 450**
observations, all on a projected alias with no ordinary selected column.
The reference raised `TypeError`. The candidate returned dictionaries
with the requested alias, as did direct evaluation.

After seeing this discrepancy we wrote a [standalone Python checker](check_projection.py)
for the 150 query round trips. It computes rows from the four original
values, preserving filtering, order, column names and the requested
annotation. A restored list query returns dictionaries, as described in
[the later Django documentation](https://docs.djangoproject.com/en/4.2/ref/models/querysets/#pickling-querysets).
This is a post hoc interpretation, independent of the framework's
implementation. It covers the observed fields and operations only.

| Implementation | Restored queries matching the checker / 150 | Changes on 300 controls | Differences from historical fix / 450 |
| --- | ---: | ---: | ---: |
| Original base | 55 | 0 | 80 |
| Submitted | 100 | 0 | 65 |
| Historical fix, twice | 135 | 0 | 0 |
| Recovered, twice | 150 | 0 | 15 |

The 300 controls comprise direct reads and serialization of whole
querysets. Twenty of the latter raised the same named-row pickling error
in every version. Unchanged exceptions count as preserved behavior,
not successful serialization. An empty result also provides weak
evidence about row types. The tests do not establish general equivalence
or superiority to the human implementation.

Run `python3 -B bench/check_projection.py` to verify the [observations](results/query-projection.json)
offline. The file stores each unique output once. For each implementation
the integer at a position selects the output for the key at that same
position, starting from zero. The checker expands and hashes each map
before scoring it.

### Reproduce the full experiment

Use the inputs and native Python setup in [the original study](PARTIAL.md).
Keep `MOSAIC_BENCH_DATA` set to the same absolute directory. In the
[frozen experiment](https://github.com/nazeeh111/Mosaic/tree/c1c9a5f)
run `python3 -B -m bench.analogy_study prepare 13406`. Review the patch
files under `analogy/13406`. In a trusted disposable environment run
`python3 -B -m bench.analogy_study run 13406`. The command writes both
decisions before executing the wider suite. In the current checkout
run `python3 -B -m bench.verify_query` for the additional comparisons.
Use `python3 -B bench/check_projection.py --pack PATH --file OUTPUT` with
the resulting `analogy/13406/extra` directory to verify the new data.


## Repeat the CLI recovery

A second [end-to-end replay](results/query-cli.json) started with
[Django commit 84609b3](https://github.com/django/django/tree/84609b3205905097d7d3038d32e6101f012c0619)
and the September trajectory alone. The CLI implementation restricts
both copied expressions to complete spans in recorded edits. The search
saw three tests and one failing input. The patch matched the earlier
experimental patch byte for byte. The offline audit replayed the decision.

The CLI made six test invocations in recovery, including one profile
and two ordinary confirmations. Separate certification reran the base,
the submission and the candidate twice. The two last runs passed 35
Django tests and two aggregate checks covering the 150 restored queries
and 300 controls. The original and submitted versions both failed the
restored-query check. Certification used the post hoc rule described
above. It cannot turn the original experiment into a blind trial.

| CLI step | Wall seconds |
| --- | ---: |
| Initialize | 16.58 |
| Import trajectory | 17.35 |
| Recover | 611.86 |
| Audit | 44.21 |
| Certify | 517.73 |
| Total | 1,207.73 |

These local measurements exclude provisioning and the original model
run. They include time waiting for a heavily loaded host.

Use a disposable environment with Python 3.11, Git and no credentials.
At the Mosaic repository root, download the pinned inputs.

```sh
export MOSAIC_BENCH_PYTHON="$(command -v python3.11)"
python3 -B -m bench.deps
python3 -B -m bench.query_recovery fetch
```

Inspect the printed source patch, archive, test patch, dependencies and
[checker](query_contract.py). The next step executes the submitted
Python code and generated candidates.

```sh
python3 -B -m bench.query_recovery run
```

The [driver](query_recovery.py) prints the solution patch path and
`work/query-recovery/summary.json`. It reuses a completed decision and
checks its identity before resuming. Use a new `--root` on both commands
for an independent run. Both commands also accept `--repo` pointing
to a repository with the pinned Git commit. This trial used a shallow
fetch of that commit.

## All follow-up assignments

The [full record](results/analogy.jsonl) includes all twelve earlier
assignments. Two retained their calibration failure. Eight of the
remaining ten had no eligible structural transfer. The rule using
evidence abstained on 16263. Structure alone attempted three candidates
there. Two failed and the first reached the 600 second timeout.
The initial driver stopped at that timeout without a completed record.
The [amended runner](https://github.com/nazeeh111/Mosaic/tree/77ee5d5)
retested the same sealed proposals and retained the repeated timeout as
unknown. Charge at least 600 additional seconds for the initial stop.
Its exact duration and CPU time are missing.

Only the known 13406 example produced a new passing answer. No later
case established generalization. The static comparison had a cap of
four. The same winning expression also appears **fifth** if that order
continues. The added coverage made it the first choice. This is an
ordering difference within a shared vocabulary.

## Can a cheaper retry lose a verified answer?

[Replay on Django 13406](results/retention.json) · [Runner](retention.py)

Using the same frozen commit and archived submission as the CLI
experiment, we imported only the source snapshots into a fresh state.
The first recovery had one proposal. A separate zero-budget recovery
with reuse off examined only the inputs and published a miss. We copied
that same closed ledger for each subsequent CLI command. Every run used
coverage mode, reran the base, confirmed the selected program twice
in fresh workspaces and passed offline audit.

| Command | Proposal cap | Outcome | Fresh test processes | CLI wall s |
| --- | ---: | --- | ---: | ---: |
| First recovery | 1 | Repair | 6 | 369.1 |
| Cheaper retry, reuse off | 0 | Miss | 4 | 241.4 |
| Earlier version with reuse | 0 | Miss | 3 | 191.3 |
| Retained answer with reuse | 0 | Repair | 3 | 193.3 |
| Earlier version with reuse | 1 | Repair | 4 | 254.8 |
| Earlier version with reuse, reduction off | 1 | Repair | 3 | 254.7 |

The earlier version (`0c5b67c`) could still rediscover the cache entry
when permitted to search. With its usual reduction step it spent a new
query trying to simplify the answer. We added the last comparison
after seeing that cost. Turning off reduction matched the new command
count. The retained version (`7ebbc6e`) found the confirmed derivation
directly with zero proposals and no profile lookup. Every successful
arm reproduced the [same patch](results/query-cli.json), which passed
all three public checks twice. The prior 37-check gate is separate.
This retry did not run it again. These are six single observations on
a shared host, with no model calls. Agent prices remain unknown.
The result concerns preservation of work, not a new repair or a
latency estimate.

After completing the CLI experiment above, use clean source trees at
the two commits. From the repository root run

```sh
mkdir -p work/old-source work/retained-source
git archive 0c5b67c mosaic | tar -xf - -C work/old-source
git archive 7ebbc6e mosaic | tar -xf - -C work/retained-source
python3 -B -m bench.retention --state "$MOSAIC_BENCH_DATA/query-recovery/state" \
  --original work/old-source --current work/retained-source --out work/retry
```

The runner refuses an existing destination. Its source digests cover
all Python modules in each tested Mosaic package. Timings and report
IDs will differ. Compare the tree and patch digests, roles, outcomes
and process counts.
