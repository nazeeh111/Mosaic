# Look for agent runs that fixed the bug and broke another behavior

[Patch-Conditioned Regression Recovery](https://arxiv.org/abs/2612.41320)
studies 67 such states with separate recovery runs. Its released dataset
was inaccessible from this environment (HTTP 403). This study uses
different inputs and answers a narrower question.

In two public September 2026 archives, how often do the *published test
reports* for unsuccessful terminal patches show a complete target fix and
an observed regression? Retain all [145 reported failures](regression-states.json)
from both snapshots, including missing reports. Earlier work here already
examined predictions, some per-case results and selected trajectories from
these archives. This is a descriptive audit of an existing population.

Require an applied patch, no infrastructure failure, at least one passing
target test, zero failing target tests and at least one failing regression
test. Check consistency with the reported issue outcome. Separate missing
or incomplete evidence. Report failures of both kinds as a different
category. Keep per-issue calls and prices when available.

The classification cannot by itself establish a regression. Check the
unchanged base and the submitted tree in the same environment before
claiming an observed break. Where executable, use the original test
contract as development feedback for a repair experiment. Measure
a second, withheld set separately. Do not substitute a public test score
for an independent result or describe an archive replay as a direct
comparison with the cited study.
