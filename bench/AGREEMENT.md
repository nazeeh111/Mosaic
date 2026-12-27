# Is there a useful edit in the intersection?

Django 12262 motivated this experiment. Three contributors made the same
small edit and introduced other errors. Their checks failed in different
ways. The recurring edit alone passed, while the default strategy missed
it. The original adaptive result stays in the [expansion study](EXPANSION.md).

Given distinct input trees that have all failed, treat a tree as a set of
edits and a set of passing checks. For each edit, find its carriers. Keep
the intersection of their edit sets only if the union of their passing
checks covers every requirement. Require distinct outcome profiles and a
new, admissible intersection. Choose once, preferring more distinct outcome
profiles, then more distinct trees, then fewer edits and a deterministic
mask order. Require parseable Python where applicable. A successful
combination still requires execution. If the first proposal fails, charge
it and use its evidence in adaptive search.

This is an application of the common-attribute operation in
[formal concept analysis](https://iccl.inf.tu-dresden.de/w/images/4/49/IntroFCA-RW2019.pdf),
combined with executable coverage. It can fail if a rare necessary edit
is lost or if the shared code is the cause of a common defect. Only
observed pass bits may support coverage. A delayed check counts as
unknown. Do not assume global novelty.

## Prospective test

We inspected stored input signatures on the previous ten issues, the four
transfer issues, and the two completed cases 12262 and 16667. The adaptive
search would have proceeded without a new first proposal on the previous
fourteen. Keep these analyses exploratory. Never use 12262 to measure
out-of-sample improvement.

Before promoting a change to the default, test it against the existing
adaptive, paired, consensus and additive strategies on six previously used
[controlled kernels](CONTROLLED.md). Use 36 seeds starting at 44800 on
each of easter, range_valid, truncate, rgb, hsv and yiq. Report proposal
activation, wins, losses and ties at one and eight extra calls, both all
episodes and distinct bases. Retain all episodes. Every method sees the
same four worker histories. Include independent checks and unsuccessful
search costs. Report repeated bases explicitly. These are fresh random
draws on familiar functions.

Separately, extend the original 14 issues with the 13 additional archives
from the paired expansion. This is transfer across incoming submissions
on known problems. Only consider a new first step if the existing public
contract still fails on every eligible input. Measure its public result
and, when it passes, check every eligible input and the proposal against
the upstream gate. Record all fourteen opportunities, including unchanged
pools and abstentions. Do not change probes based on elicited outcomes.

If this intervention only recovers the motivating case, or the fresh
comparison shows losses without a clear compensating gain, retain it as
a research diagnostic. Do not promote a new default on that evidence.

## Outcome

**Do not change the default.** This rule activated on two of 216 draws
and changed no final answers at either cap. Of 176 episodes where all
inputs failed, the adaptive and agreement strategies both recovered 15
after one new proposal and 102 after eight. Deduplicating by base keeps
the first ordered episode for each kernel and original text. That leaves
154 bases with 142 failed pools.

| Method | One extra | Eight extra | Distinct bases, one | Distinct bases, eight | Total probes, eight | CPU s, eight | Wall s, eight |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Adaptive | 15 | 102 | 6 | 73 | 4,102 | 8.28 | 320 |
| With agreement | 15 | 102 | 6 | 73 | 4,102 | 8.80 | 343 |
| Paired | 19 | 102 | 7 | 73 | 4,096 | 6.21 | 224 |
| Additive | 23 | 53 | 9 | 26 | 4,248 | 8.77 | 345 |
| Repeated edits | 5 | 6 | 3 | 4 | 3,453 | 5.93 | 222 |

The first four columns count new successes over fully failed pools.
The remaining columns charge every episode, including misses and selection.
Time includes simulated worker generation, search and final assessment.
These repeated draws can share functions and inputs. The low activation
rate leaves little evidence about effectiveness conditional on activation.

The 13 extra archives added 37 distinct trees to the 110 from the known
14 issues. Eight enlarged pools already contained a passing input on
the public checks. The rule abstained on five others. Its one proposal
on SymPy 19783 passed just one of four public checks. No proposal reached
the independent gate. Original inference prices are unavailable. Search
required no model calls. The 6,236 seconds of charged probe time include
4,263 seconds of reused prior measurements. The changed issue pool was
checked on the same base and named public checks. Preparation of the
new edit spaces and first nominations took a further 198 seconds. The
probe processes used 284 CPU seconds including reused calls.

See the [controlled rows](results/agreement.jsonl) and
[incoming observations](results/incoming.jsonl). Reproduce from `7a8b6d0`
with `python3 -B -m bench.agreement`. For the real replay, use the
native environment, prepare both sets of predictions with `bench.sources`
and `bench.expand fetch`, review them, then run `python3 -B -m bench.incoming`.
Only prior input observations are reused. Each issue's base is rechecked,
and newly submitted trees are run on the original public contract.
