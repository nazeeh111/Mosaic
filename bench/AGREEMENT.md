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
