# Recovery from a single multilingual run

A September 2026 [Gemini 3.5 Flash archive](https://github.com/SWE-bench/20260902_mini-v2.4.6_gemini-3-5-flash/tree/8dcca98587e7f698753903e3b1747eb5dc013cb1)
and its [per-instance reports](https://github.com/SWE-bench/experiments/tree/40f164d5b8f1d249bf95a6df8b74b577fd8e519d/evaluation/multilingual/20260902_mini-v2.4.6_gemini-3-5-flash)
supply the episodes, reported USD and API calls. The archive has 260
predictions and 264 labels, including 63 reported failures. Four of those
had no prediction. Preserve them in the cost accounting. The
[data-only screen](multilingual.py) considers nonempty failed predictions
of at most 14,000 characters, one to four source paths, and the path and
extension filters in `eligible`. It replays no archived command.

## An importer failure

The initial reader found one distinct diff in each of 56 screened episodes.
An identical shell startup warning preceded commands in many of the logs.
Remove a single recognized line only when it recurs in successful tool
results in the same episode and the next line begins a Git diff. Keep
the original file hash and the labels of affected events. Still require
an unfiltered diff or an explicit selector for the complete scope and
a matching tool call. Compare the resulting diff texts and individually
apply the proposals to the [pinned base revisions](multilingual.json).
Check exact editable bytes. A change in index lines or context need not
give a different implementation.

Fourteen episodes had multiple diff strings after normalization. Ten
yielded multiple applicable non-base trees, with 17 earlier distinct
states beyond the submitted trees. A rejected out-of-scope diff remains
in the evidence. Four diff sets each collapsed to one tree. Extra
combinations count structural opportunities, including ones that may
fail to build. Run `python3 -B -m bench.multilingual` to reproduce.

## Execution design

Freeze this design after screening. Use all four multi-state cases for
which Ruby or a Java compiler is already available. They have 2, 2, 4 and
3 distinct states respectively. Selection depends on local runtimes and
variation in archived patches. Only the problem statements, base APIs,
structural counts, execution costs and published failure labels were
reviewed for design. Preserve all cases and unsuccessful searches.

| Case | Search behavior | Independent comparison |
| --- | --- | --- |
| fluent__fluentd-3641 | Parse bracketed IPv6 and conventional host endpoints without opening a socket | Address / port pairs from additional hostnames, IPv4 and IPv6 spellings |
| google__gson-2311 | Preserve integer equality and distinguish unequal large integers with equal low bits | Matrix of numeric values, equality in both directions and hash behavior |
| jekyll__jekyll-9141 | A relative and an absolute path referring to the same source should not conflict | Repeated and distinct documents mapping to identical or different output paths |
| rubocop__rubocop-13560 | Do not flag ordinary lowercase nul strings, retain documented device checks | Device spellings in different parent contexts |

Exercise the actual modified methods under small local fixtures. Stub only
unrelated host facilities such as the logger, network listener and lint
reporter. Calibrate the base and upstream implementation against both
contracts. Compare against the upstream implementation on independent
inputs. No reference code or extra examples may enter search. If a fixture
requires additional setup, preserve the initial outcome and document
the amendment. Do not score a broken positive control as a method miss.

Run terminal selection, all-snapshot selection, adaptive, paired, additive,
repeated support, greedy and seeded random. Charge every strategy for its
actual distinct input checks and at most 12 additional proposals including
reduction (seed 378). Seal choices before disclosing the gate for that
case. Repeat passing proposals in separate processes. Grade every input
individually. Distinguish an accepted terminal, recovered abandoned state
and new solution across an entirely failed episode. Also enumerate the
small finite sets after sealing to distinguish vocabulary and ranking
failures. Count per-episode paid calls and reported price once. Trace
spans omit unobserved startup and shutdown, and must remain separate
from local check and planning times. Executions of these fixtures do not
constitute official benchmark reruns.
