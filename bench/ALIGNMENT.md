# Do actual submissions disagree inside the same replacement?

## Protocol before inspecting counts

A [regression test](../tests/test_refinement.py) caught an unreachable
solution. Two workers replaced the same line with a common implementation
and two extra assignments. They fixed opposite assignments. The original
search exhausted the base-relative choices without a solution. Aligning
the two worker versions let [the new rule](../mosaic/projection.py)
exchange one smaller edit. The same issue can occur in files created
independently. A controlled example cannot establish how often it matters.

Crossover has an extensive [program repair literature](https://www.cs.cmu.edu/~clegoues/docs/oliveira-ese18.pdf).
[PatchFusion](https://arxiv.org/abs/2607.01597) already performs deterministic
fusion. Compare to simple donor-to-donor crossovers before attributing
a gain to measured outcomes. Here the question is whether contrasting two
programs with identical surrounding edits can expose a useful change hidden
by the repository-relative representation.

Run the [text screen](alignment_screen.py) on both populations from
[the earlier archive scan](RECURRENCE.md). Preserve exclusions and count
malformed hunks. The primary population requires a reported application.
The wider population includes submissions without application records.
Read no reference solution, grading patch or new outcomes at this stage.
Use the original path and old-file line, column and removed text to match
sites. Compare the inserted alternatives using the product's local rule.
Record the two submission digests, whether the remaining edits agree, and
digests of possible replacements. Count each pair once per issue.

This is an opportunity screen. A unified diff shows only some of the
source. Repeated lines, context width, newline conventions and mismatched
base revisions can all change alignment. Omit changes to test files and
new files under the existing screen's rules. A match does not establish
that either submission was applied, that the product would retain a
particular move or that behavior transfers. Inspect only pinned base
files for a second check. Do not execute the submissions in this screen.

For a first native follow-up, take the first four distinct previously
untried cases in lexical order from Django, Requests and SymPy where the
broader screen reports a pair with matching surrounding edits. These
are the projects with prepared historical environments in this workspace.
If fewer than four qualify, report that shortfall. Record any unavailable
checkouts and pairs lost on exact application. Retain every matched pair
per chosen case. Grade the eligibility of those cases separately before
claiming recovery. Any later exploration of unmatched contexts is a
different development study.

Previously acquired issue numbers in the local historical source archive
are excluded from that selection. The list was recorded before this screen.

```text
1142 1724 1766 1921 2317 2931 5414 5840 6028 7205 10356 10973 10999
11206 11400 11477 11820 11848 11885 12262 12406 13091 13195 13212 13406
13512 13798 14140 14155 14170 14248 14315 14531 14534 14608 14631
14725 15022 15103 15563 15629 15741 15809 15875 15916 16263 16429
16502 16560 16597 16667 16950 17139 17655 18211 19783 20438 22080
```

## Findings from submitted text

The screen was published at [34b89a0](https://github.com/nazeeh111/Mosaic/commit/34b89a009e5eb23cc916a69611e781a4cb4d555b).
Only ten issues in the stricter population had a candidate pair with
all surrounding edits equal. The broader population contained 128 such
issues. Many more pairs disagreed elsewhere. The latter category can
include changes that are beneficial and independent, or changes with
dependencies. The current operator does not generalize to them.

| Text stage | Reported application | Including unknown application |
| --- | ---: | ---: |
| Predictions meeting the earlier screen | 1,483 | 4,985 |
| Distinct submitted diffs parsed into regions | 1,480 | 4,847 |
| Additional distinct malformed diffs omitted | 0 | 12 |
| Pairs with any shared replacement | 86 | 2,324 |
| Issues with any shared replacement | 53 | 271 |
| Pairs with identical surrounding edits | 10 | 397 |
| Issues with identical surrounding edits | 10 | 128 |

[Results](results/alignment-screen.json.gz) contain only digests and
counts. A matching digest means the text is the same, without a guarantee
of behavior. A pair can contain several smaller exchange candidates.
Counts deduplicate prediction texts within each issue. The populations
overlap and cannot be added.

Recount without a network connection from the project root.

```sh
python3 -B -m bench.alignment_screen --read bench/results/alignment-screen.json.gz
```

For a fresh screen, obtain [the 30 pinned archives](EXPANSION.md) and
run `python3 -B -m bench.alignment_screen --record work/recount.json.gz`
with a new destination. Compare the decompressed JSON. Reapply the
selected pairs with `python3 -B -m bench.alignment_pool --download`.
The latter verifies selection against the published screen before
running Git on the pinned files. It writes submitted patches for local
review under `work/alignment`. Neither command executes a submission.

## Native follow-up plan

The original rule selected Django 11138, 11239, 11265 and 11292. The
[pins](alignment-inputs.json) identify four original Git revisions and
22 distinct diff texts across 28 pairs. Use the GitHub archive of the
exact base commit for each task. The issue text supplied to the test
author is the stripped first-user PR description from the
[pinned task transcripts](https://github.com/SWE-bench/20260901_mini-v2.4.2_gemini-3-5-flash/tree/2f6637a2557da1f7b5f2b583ab7090a077bbeed2/trajs).
Only this field enters task design. The independent test author has the
base files and issue, without access to submitted code or reference
changes. The original cases were selected for a structural opportunity,
so even a clear advantage would be conditional on this filter.

Retain all four assignments. Pool all unique applicable input programs
from the chosen pairs per task. Keep surviving donors even when their
partner cannot be applied. Sort by tree identity. Do not edit submitted
diffs to make them apply. Freeze the public driver and the following
methods before testing any input. Run the base and each input once
under the same public checks. Prioritize the first public passing input.
Allow up to eight **additional distinct programs** per method, seed 378,
stop at the first public success, no reduction. Compare at one and eight.

* Run selection alone, whole input unions, token agreement, greedy,
  additive, evolutionary, uniform random, matched neighbors and the
  ordinary adaptive search. Include the repository-base three-way
  merge as another comparator.
* Compare adaptive `--propagate` version 5 with its immediate predecessor
  version 4. Also use the same expanded vocabulary without the special
  first moves and an unranked local crossover using just the retained
  aligned replacements in source order. These ablations distinguish
  useful new programs from useful search priorities.
* Cache identical executions across policies. Each method pays for all
  its requested programs. Publish full traces, wall and CPU, failures,
  missing observations, setup and controls. Correlating several pairs
  from the same task cannot create additional independent wins.
* Only after the decisions are sealed for all cases, obtain upstream test
  changes. Run methods from the affected Django classes and require a
  failing base, passing upstream control and unambiguous target verdicts.
  Flag environment-specific databases or unavailable dependencies.
  Review every candidate and use isolated, credential-free checks.
  Never start a database client or contact an external service in an
  evaluation. A mock cannot establish compatibility with a live server.
* Test all inputs and all distinct nominations on the independent gate.
  Confirm a new passing answer twice with Git. With no available gate,
  missing input verdict or failed control, leave the case inconclusive
  for the corresponding claim. Retain rejections, ordinary selections,
  misses and uncovered work. Original model cost is unavailable.

### Input and implementation record

Twenty submitted diffs produced 20 distinct changed files. Two diffs
on 11138 did not apply. Pool preparation took 158.22 seconds including
local data reads and extraction on this host. Of 28 matched pairs, two
lost a member and 13 did not receive their own retained replacement
after deduplication and the vocabulary cap. The remaining 13 pairs
contributed 39 retained aligned edits. These counts precede behavioral
evaluation.

| Django task | Submitted | Applied | Matched pairs | Pairs with retained edits | Edits |
| --- | ---: | ---: | ---: | ---: | ---: |
| 11138 | 7 | 5 | 7 | 5 | 12 |
| 11239 | 3 | 3 | 2 | 2 | 3 |
| 11265 | 10 | 10 | 18 | 5 | 16 |
| 11292 | 2 | 2 | 1 | 1 | 8 |

The [public driver](fixtures/alignment.py) came from a separate agent.
It obtained 2/9, 3/8, 2/6 and 5/8 on the four base checkouts in table
order. The independently authored file had SHA-256
`393d568eed61be3c6dacb29552e8a265cede9f5a0ffc0b1e2cdd5f06bfb728b2`.
Formatting and lint comments preserve its Python syntax tree.

The 11138 issue spans SQLite, Oracle and MySQL. Every eligible input
only edits MySQL. Retain the full issue and report this likely blind
spot. The SQLite tests run on an in-memory database. MySQL and Oracle
are tests of generated SQL. The 11239 checks mock the launch of psql,
require conventional libpq environment variables and preserve command
arguments. None of these tests establishes a live database connection.
All submitted changes were inspected before execution.

The minimal dependency staging used earlier omits generated pytz name
tables. The new [preparation](alignment_deps.py) uses the pinned package
generator with all installed zone files and aliases in `tzdata.zi`.
The host identified 597 zones, with 433 common names. The original
staging and earlier experiments remain unchanged. Use a host with a
complete time-zone database at `/usr/share/zoneinfo`. The [comparison](alignment_study.py)
runs in separate processes. It records test drivers, dependency source
digests, the timezone database digest, binary identity and individual
measurements. Each completed command is saved before another starts.

```sh
export MOSAIC_BENCH_PYTHON=/absolute/path/to/python3.11
python3 -B -m bench.alignment_deps
python3 -B -m bench.alignment_pool --download
# Review the staged programs under work/alignment in an isolated environment.
python3 -B -m bench.alignment_study
```

### Sealed public results

The [fourteen policies](https://github.com/nazeeh111/Mosaic/tree/df0187b97a744c85c0f348c080515125b5e04639)
produced **zero new public passes**. Every method selected the same
existing program on 11292. Both of its supplied programs passed the public
checks. The other three assignments had no public pass. There were
26 unavailable observations out of 86 distinct programs. The recorded
last exception names were 21 `NameError`, two `UnboundLocalError` and
three `AttributeError`. These trials count toward both budget and cost.
An unavailable observation cannot count as a negative test result.

The earlier version and ordinary adaptive search asked for the same
programs. Version 5 and the expanded vocabulary with the early priority
disabled asked for the same programs. Only 11239 distinguished the two
versions. Three new trials there gave two public failures and one missing
result. This comparison supplies **no benefit** for the new priority,
even after selecting cases on a structural opportunity. The controlled
two-worker example establishes reachability only.

| Policy | Additional trials | Unavailable | CPU seconds | Wall seconds |
| --- | ---: | ---: | ---: | ---: |
| Select | 0 | 0 | 26.60 | 399.29 |
| Whole unions | 8 | 0 | 36.21 | 551.19 |
| Consensus | 0 | 0 | 27.36 | 422.16 |
| Greedy | 16 | 7 | 44.94 | 664.18 |
| Additive | 16 | 7 | 44.93 | 657.65 |
| Evolutionary | 16 | 10 | 45.15 | 680.14 |
| Random | 16 | 8 | 44.89 | 660.87 |
| Matched neighbors | 16 | 6 | 45.11 | 676.57 |
| Adaptive | 16 | 7 | 45.51 | 695.07 |
| Repository merge | 8 | 0 | 35.60 | 543.62 |
| Propagation v4 | 16 | 7 | 45.52 | 689.76 |
| Propagation v5 | 19 | 8 | 48.71 | 736.23 |
| Expanded vocabulary | 19 | 8 | 48.82 | 741.45 |
| Unranked local crossover | 19 | 9 | 49.02 | 732.71 |

Each row also pays for the 24 base and input trials. CPU combines parent
planning and child process CPU. Wall time includes Git application,
test time and planning under load, with data preparation, publication,
independent grading and original generation outside this table.
The recorded search uses zero model calls. Raw diagnostic tails and
worker source are omitted from [the public archive](results/alignment-public.json.gz).
Recount with `python3 -B -m bench.verify_alignment`. Rebuild the archive
from locally measured outcomes with `--pack work/alignment --file work/second.json.gz`.
New measurements can have different timings.

## Upstream verdicts

[All 56 public choices](https://github.com/nazeeh111/Mosaic/commit/ce7fc07a3f4dec9428e07db79a8c750a49438735)
were published before retrieving the test changes. No method delivered
an accepted repair. Three of four assignments had valid controls and
all 15 eligible programs on them failed an independent test. On the
fourth, 11138, the reference itself missed two public checks and two
target methods were unavailable. Its five input verdicts are inconclusive.

| Django issue | Methods mapped | Targets | Methods skipped per input | Verdict |
| --- | ---: | ---: | ---: | --- |
| [11138](https://github.com/django/django/pull/11138) | 28 | 3 | 4 | Two target skips. Five programs failed one available method each. |
| [11239](https://github.com/django/django/pull/11239) | 6 | 5 | 0 | All three missed passing the connection options to the shell. |
| [11265](https://github.com/django/django/pull/11265) | 31 | 1 | 1 | All ten failed exclusion on a filtered relation. The skipped method was outside the target. |
| [11292](https://github.com/django/django/pull/11292) | 3 | 1 | 0 | Both public passes failed. The selected input failed again in a fresh checkout. |

On 11292 the public exercise added a flag to a default parser hook.
Both workers changed that hook. The historical management command
overrides it, so the real subprocess rejected the flag. All 14
methods made the same selection. This is one repeated false positive
on one issue, independent of search order.

On 11138 the base and all five applied programs failed the available
date conversion regression. The historical change also modified the
SQLite and Oracle backends outside the worker file. The upstream code
passed the available historical methods but failed both SQLite
other-zone checks from the independent test author. We did not relax
the contract. The original runner reported two invalid control results
because a class raised `SkipTest` during setup. The [corrected reader](../tests/test_class_skip.py)
accounts for the class's two methods as skips and rejects unexplained
partial execution. The first invalid calibration is retained.

### Costs and reproduction

The full grade including controls required 33 executions, 726.38 elapsed
seconds, 279.62 checkout seconds and 50.89 child CPU seconds including
checkout. Adding that grade to the public work gives 1,405.29 elapsed
seconds for selection, 1,701.07 for ordinary adaptive search and 1,742.22
for version 5. All 14 methods use the same grade set. These are charges
per comparison, with shared executions counted once per method. The
initial invalid calibration separately used three calls, 111.49 elapsed
seconds including setup and 4.11 child CPU seconds. The logged totals
exclude controller overhead, the earlier pool preparation, downloads and
original worker time and cost. No inference was used in recovery or grading.

```sh
python3 -B -m bench.verify_alignment_gate
```

[Per-method verdicts](results/alignment-grades.json.gz) include the
original skipped class, setup and failed calibration. For native reruns
use the same absolute `MOSAIC_BENCH_DATA` and `MOSAIC_BENCH_PYTHON`
across checkouts. After the public steps, check out `b6b192e` for the
first two commands below. The third and fourth use `aa261d6`, which
changes only the treatment of class skips in the historical runner.
Use the current verifier for the final command.

```sh
python3 -B -m bench.alignment_gate controls
python3 -B -m bench.alignment_gate grade 11239 11265 11292
python3 -B -m bench.alignment_gate controls 11138 --out "$MOSAIC_BENCH_DATA/alignment/class_aware"
python3 -B -m bench.alignment_gate grade 11138 --out "$MOSAIC_BENCH_DATA/alignment/class_aware"
python3 -B -m bench.verify_alignment_gate --pack "$MOSAIC_BENCH_DATA/alignment" \
  --file "$MOSAIC_BENCH_DATA/independent-recount.json.gz"
```

The grade stage checks out unmodified upstream tests plus the pinned
test changes and compares the pinned submissions against the published
decisions. Public identities include local interpreter and dependency
digests. To compare a newly generated public record under a different
environment, compare its exact decisions, check names and source identities
separately before drawing conclusions.
