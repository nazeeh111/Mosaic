# Can a Python check save a wasted proposal?

A search may spend its last execution on a file that cannot be imported.
The [hook comparison](HOOKS.md) exposed a syntax error. We also saw
26 missing outcomes in the [four-task panel](ALIGNMENT.md), 21 of
them name errors. Using a syntax check and counting every rejection
as a failed test would corrupt the evidence. An unrelated version of
Python can reject valid syntax. A missing global can be provided
dynamically. Ordinary tests may never take the affected branch.

## Protocol

Use all proposed programs from the [four](ALIGNMENT.md) and
[five](REBASE.md) historical Django comparisons. Count each distinct
program once per issue, excluding the base and original workers.
These outcomes exist already. Report the two cohorts separately.
The four-issue panel inspired the hypothesis. This is a retrospective
screen, with no new end-to-end recovery claim.

Compare these predictors of an unavailable test outcome.

1. Compile the changed Python files with the harness interpreter.
2. Also look for a newly referenced global name with no definition
   in that module, relative to the base. Use Python's symbol tables,
   imported names and builtins. Skip wildcard imports.
3. Compare a dedicated linter. Use isolated Ruff with F821 and F823
   on the same bytes. Compare sets of messages with the corresponding
   base, including compilation failures for all methods.

Reconstruct every queried program. Require identical tree hashes and
ordered decisions before scoring. For each screen, distinguish caught
unavailable outcomes from warnings on measured programs. Report the
lost available outcomes, including public hits, per issue and in total.
Account for test time associated with each group and for analysis costs.
Static timing and historical execution time can reflect quite different
system loads. An avoided test cost is only an upper bound. Search order
can change the remaining proposals and the final result.

Do not introduce a default hard filter. Prefer a scheduling experiment
only if the signal spans issues. Check whether most gains can already be
obtained with the simpler tool. Any later implementation must preserve
evidence and decision replay. A reported success still needs execution.

## Findings

We rebuilt all 239 distinct proposed programs. The ordered tree IDs
and decisions agreed with the published searches. The [record](results/static.json.gz)
retains each tool's warnings by tree. Two reconstructions yielded the
same flags. An available observation means the driver returned a
complete test vector. It can still include failed assertions.

| Panel | Screen | Flagged unavailable | Flagged available | Historical elapsed seconds of flagged unavailable tests | Analysis elapsed / CPU seconds |
| --- | --- | ---: | ---: | ---: | ---: |
| Four issues | Compilation | 0/26 | 0/36 | 0 | 19.06 / 0.69 |
| Four issues | Plus symbols | 21/26 | 0/36 | 335.01 | 70.16 / 2.48 |
| Four issues | Plus Ruff | 23/26 | 0/36 | 360.99 | 20.20 / 0.89 |
| Five issues | Compilation | 8/8 | 0/169 | 85.24 | 42.31 / 1.62 |
| Five issues | Plus symbols | 8/8 | 41/169 | 85.24 | 150.06 / 5.62 |
| Five issues | Plus Ruff | 8/8 | 42/169 | 85.24 | 44.10 / 2.08 |

No warning covered either of the two additional public hits. There
were no proposed programs on 11292 and 14155, since selection stopped
each search. Compilation warnings were concentrated on 15916. The
extra unavailable observations caught by Ruff were on 11138 and 11239.
The linter missed all three attribute errors on 11265. It flagged 25
usable observations on 14725, 13 on 15741 and four on 15916. Of those
42 programs, nine passed at least one check. Even an all-failure vector
can be useful for reasoning about other edits.

### What if warnings change the order?

In an exploratory follow-up, take only the first proposed program of
each method on each issue. These proposals use no feedback from later
executions. Deduplicate them. Draw at most one or three programs per
issue, first uniformly, then prioritizing programs with no warning.
Compute the exact mean counts over all orders within each priority tier.
For instance, if two draws remain for a tier of five, each program
contributes two fifths of its cost and result. Never discard a program.
This comparison uses fixed batches. A later adaptive proposal can change
when the preceding observations change.

| Panel and limit | Tests drawn | Unavailable with uniform order | With compilation | With symbols | With Ruff |
| --- | ---: | ---: | ---: | ---: | ---: |
| Four, one | 3 | 1.393 | 1.393 | 0.643 | 0.143 |
| Four, three | 8 | 3.679 | 3.679 | 3.429 | 3.429 |
| Five, one | 4 | 0.375 | 0 | 0 | 0 |
| Five, three | 12 | 1.125 | 0 | 0 | 0 |

All orders had the same expected count of public hits. The first panel
had zero. The second had 0.143 at one and 0.429 at three. With one draw,
prioritizing Ruff's unflagged programs changed expected historical test
time from 46.15 to 45.41 seconds on the first panel and from 76.25 to
79.68 seconds on the second, before analysis costs. Fewer missing
results did not reliably save time. We did not change the default
planner or add a linter dependency to Mosaic.

### Reproduce

Run `python3 -B -m bench.static_screen` offline. The checker reads the
original pinned observation tables and the flags above. It never needs
Ruff in this mode.

For a fresh reconstruction use the [alignment](ALIGNMENT.md) and
[rebase](REBASE.md) prepared input pools in `MOSAIC_BENCH_DATA`, Python
3.14.7 and Ruff 0.16.2. Run `python3 -B -m bench.static_screen --measure
--file /tmp/mosaic-static-new.json.gz` with a new output path. The code
replays decisions against the original observations. It checks every
reconstructed program and patch digest. No submitted source is executed.
Ruff runs once per issue with proposals. The costs above include
compilation for each alternative. Reconstructing the historical
searches took another 1,185.90 elapsed and 44.34 CPU seconds before
analysis. An [earlier pass](results/static-pilot.json.gz) without caching repeated patch validation
took 1,269.15 elapsed and 46.70 CPU seconds for reconstruction.
