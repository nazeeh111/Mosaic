# Which examples can a new worker use?

A worker who needs to fix an empty input can learn from a version that
handled empty input correctly, even if that version broke round trips.
It also matters when nobody has demonstrated a needed behavior.
[Mosaic's handoff](../docs/usage.md#5-handle-an-unsuccessful-search)
separates the two. Run `mosaic reproduce` to recheck the actual witness
and retrieve examples for the missing checks.

## What the recorded programs contain

The [checker](witness_examples.py) replays two existing sets of
measurements. These are retrospective tables. We inspected the number
of missing checks, available examples and multi-example cases before
choosing to cover all demonstrated gaps. Each table represents one
method on one issue or episode. Methods on the same issue reuse inputs.
This measures the evidence available for a subsequent worker. It does
not measure whether another worker solves more tasks.

* The historical panel includes all 86 methods and issues in the
  [original](results/production.jsonl) and [transfer](results/transfer.jsonl)
  decisions on 14 issues. Use the program's position in each trace as
  the row ID, following the [diagnosis comparison](CERTIFICATES.md).
  Original edit masks are unavailable in these tables. Position affects
  ties between programs with equal numbers of passing checks.
* The controlled panel includes all 2,160 method and episode tables from
  [the recurring fault study](EXPERIENCE.md), with their actual edit
  masks. Each program has 48 public checks. Do not use private examples
  for diagnosis. Include selection-only as a method.

For both panels skip any table with a public pass. A rejected proposal
would need a stronger public contract before diagnosis. On every
other table choose the program with the most observed passes. For
each missing check use exhaustive comparison against the other rows
to check the smallest possible loss of already working behavior.
For the set of missing behaviors with at least one observed pass,
enumerate subsets of distinct gain sets by increasing size. Require
actual examples for all those behaviors. Separately count what happens
when taking the first available example for each check, or repeatedly
choosing a row covering the most remaining checks. Greedy ties follow
trace order.

| Count | Historical | Controlled |
| --- | ---: | ---: |
| Tables | 86 | 2,160 |
| Tables with a public pass | 54 | 985 |
| Tables with work left | 32 | 1,175 |
| Missing checks summed over those tables | 78 | 36,918 |
| Missing checks another row passed | 18 | 1,831 |
| Tables with an example for the default focus | 10 | 35 |
| Tables with an example for any missing check | 18 | 523 |
| Tables with examples for every missing check | 10 | 35 |
| Tables needing more than one example | 0 | 213 |
| All rows showing a useful gain | 138 | 2,596 |
| First example per check after deduplication | 18 | 962 |
| Greedy examples | 18 | 858 |
| Mosaic examples | 18 | 858 |
| Independently enumerated minimum | 18 | 858 |

Every count reported as a minimum matched direct enumeration. Greedy
tied the result in both panels. On the historical panel even the
first-example rule matched it. The benefit demonstrated here is that
a worker can find examples beyond the default focus with a checkable
size claim. On 14 of 32 historical misses no measured tree had any
missing behavior to show. In such cases the handoff must request new work.

Run from the checkout without a network connection or new agent calls.

```sh
python3 -B -m bench.witness_examples
python3 -B -m unittest discover -s tests -p test_reproduce.py
```

The verifier compares sets of names and counts subsets independently of
the hitting-set implementation. It prints decision digests and charges
its own CPU and elapsed time separately from the original measurements.
The first complete replay took 1.01 CPU seconds and 44.21 elapsed seconds
on a busy host. No additional model or program evaluations went into
these tables. The CLI runs the full witness again on a live replay.
The [small-table tests](../tests/test_reproduce.py) cover skipped checks,
a case where greedy takes three trees and two suffice, tampering, changed
inputs, and a known success that predates a cheaper failed retry.

## Isolate a change

When two programs both pass exactly the witness's checks, either can
show what is missing. Pick the one that makes the transition easiest to
locate. The [implementation](../mosaic/diagnosis.py) restricts both
endpoints to admissible, fully measured programs from one report. The
ending program has to pass the chosen missing check. First minimize how
many previously passing checks it loses. Then minimize the total
number of added and removed edit IDs between the two programs. Break
ties by how many edits separate the starting program from the witness,
then the starting and ending masks. Each mask is a set of edits encoded
as bits. A difference of one is optimal when verdicts differ.

This minimum concerns recorded derivations. One edit can span a whole
file. A smaller number of edit IDs need not mean fewer bytes or less
reasoning. The comparison makes no claim about unrecorded programs
or the reason a test changed. With deferred checks, the ordinary
contrast can have a better bound than the fully measured pair. The
[CLI](../docs/usage.md#5-handle-an-unsuccessful-search) checks the patch
by applying it to the starting tree and reruns both endpoints. It
reuses the newly executed witness if it serves as the starting program.

### Retrospective comparison

Use every recorded method on two controlled panels with actual edit
masks. The historical issue tables above contain positions only and
cannot support an edit-distance comparison. For each demonstrated
missing check, compare all ordered pairs independently using sets of
edit IDs. The baseline chooses the shortest transition from the fixed
witness at the same loss. This counts each method on each task
separately, including overlap. Checks within a task can be correlated.

| Quantity | [Recurring faults](EXPERIENCE.md) | [Transfer panel](DISTANCE.md) |
| --- | ---: | ---: |
| Method and task tables | 2,160 | 3,456 |
| Unresolved tables | 1,175 | 1,782 |
| Unresolved tables with any example | 523 | 767 |
| Missing checks | 36,918 | 54,075 |
| Missing checks with an example | 1,831 | 3,126 |
| Shorter transitions | 135 | 393 |
| Tables with at least one shorter transition | 50 | 113 |
| One edit from fixed witness | 673 | 1,087 |
| One edit from matching behavior | 736 | 1,191 |
| Total edit IDs from fixed witness | 3,667 | 7,108 |
| Total edit IDs from matching behavior | 3,514 | 6,690 |

All 4,957 choices matched the independent minimum. Use
`python3 -B -m bench.pair_study` offline. The first replay took 0.86 CPU
seconds and 24.51 elapsed seconds without new program executions. Live
reproduction costs extra and is opt-in. Run
`python3 -B -m unittest discover -s tests -p test_pair.py` for fresh
executions, changed results, incomplete comparisons and unrelated edits.
No study here measures the next agent's repair rate.
