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

## Local execution outcomes

[Method-level decisions and costs](results/cross-language.json) ·
[Gson JUnit run](results/junit.json) · [Reported input prices](results/multilingual.json)

| Issue | Reported USD | Calls | Observed span s | Additional local search and gate s¹ | Terminal only | Adaptive with earlier edits |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| Fluentd 3641 | 0.2121 | 39 | 106.2 | 28.6 | Passed the narrow fixture | Same input |
| Gson 2311 | 0.7802 | 40 | 311.6 | 144.2 | Rejected | Earlier implementation passed |
| Jekyll 9141 | 0.7155 | 64 | 360.0 | — | Unscored | Unscored |
| RuboCop 13560 | 0.4214 | 49 | 174.8 | 31.2 | Rejected | Earlier implementation rejected |

¹ Adaptive method charge includes public checks, planning, independent
comparisons for the base, candidate and snapshots, and repeat confirmation
when applicable. Local times reflect concurrent work on this machine.
Input preparation, calibration, the reachability study and further checks
are separate costs. Building the shared Gson support classes took another
61 seconds. Measured agent spans exclude unobserved work. All four runs
together cost a reported $2.13 and 192 API calls. Local recovery invoked no
model. There is no known all-in price for the machine time.

The comparison exposes **one useful abandoned implementation** across
four assigned cases. All strategies with snapshots could select it.
No strategy selected a new accepted combination on these fixtures.
Fluentd's local check used valid endpoints. The upstream tests also
require rejection of invalid endpoints. Passing the valid examples alone
cannot establish a fix. Jekyll's upstream fix changed `site.rb`, outside
the archived `doctor.rb` scope, so there was no valid positive control.
Two of 36 RuboCop trees passed the single-string examples and comparison
grid during post-selection enumeration. Neither was nominated. The
upstream regression also depends on other strings in the file.

### Checking the Gson result against upstream tests

The earlier implementation retained both sides of a large integer
comparison. The terminal implementation handled two big integers but
missed the case where one operand was a long. On the local 2,704-pair
grid only one of the six reachable implementations matched the reference
and passed all public checks. After sealing the choices, we fetched the
[upstream test patch](https://github.com/SWE-bench/swe-bench-multilingual-tasks/blob/6e08cbcd763c869abd7aae4bcb9e1b3991180777/tasks/google__gson-2311/test.patch).
We applied it to the original `JsonPrimitiveTest.java` and ran the full
test class with JUnit. No test was translated or dropped.

| Implementation | Passed | Failure |
| --- | ---: | --- |
| Unmodified Gson | 25/26 | `testEqualsIntegerAndBigInteger` |
| Upstream fix | 26/26 | — |
| Gemini final | 25/26 | `testEqualsIntegerAndBigInteger` |
| Earlier Gemini edit, two fresh JVMs | 26/26 each | — |

We used Corretto 11.0.32.1. Maven Central was inaccessible on this runner.
The [dependency manifest](junit.json) pins the JUnit 4.13, Truth 1.0.1
and supporting JARs distributed in [Bazel 6.5.0](https://github.com/bazelbuild/bazel/tree/2aa603bd77e5c41d546b6cd1a81e4bd5069b1149/third_party).
Gson declares JUnit 4.13.2 and Truth 1.1.3. The local fixture compiles the
real production package and leaves the version string template in
`GsonBuildConfig` unchanged. Test and candidate classes are compiled
from source. This verifies the named class on the stated environment.
A full project or container run is still a separate evaluation.

### Reproduction

Use Python 3.11+, Git, a JDK with `java` and `javac` on PATH, and Ruby
with JSON and WEBrick. We used Ruby 2.6.10. Use the frozen search at
`30cc0db` for the original grid and the current checkout for JUnit.

```sh
python3 -B -m bench.cross_language fetch
```

Inspect downloaded patches in `work/sept2`. The following execute reviewed
third-party code in fresh directories. Use your own isolated runner.

```sh
python3 -B -m bench.cross_language run
python3 -B -m bench.cross_language evidence
python3 -B -m bench.junit
```

The last command can also be used on its own. It stages the pinned
archives and test dependencies locally, and prints every test count
and failure name. The result is written to `work/sept2/junit.json`.

## Turning two false positives into a next task

The upstream tests exposed a gap in each Ruby fixture.
[Fluentd](https://github.com/SWE-bench/swe-bench-multilingual-tasks/blob/6e08cbcd763c869abd7aae4bcb9e1b3991180777/tasks/fluent__fluentd-3641/test.patch)
also checks invalid endpoints. The terminal patch passed the local
valid-input check, then failed both extra invalid-input checks. The
reference rejected both as expected. The fixture intercepts construction
of the HTTP server and opens no socket.

[RuboCop](https://github.com/SWE-bench/swe-bench-multilingual-tasks/blob/6e08cbcd763c869abd7aae4bcb9e1b3991180777/tasks/rubocop__rubocop-13560/test.patch)
needs two different answers for the literal `NUL`. Ignore it in isolation
and flag it when the file also contains `/dev/null`. The new fixture
models both syntax trees and invokes the investigation hook if present.
The reference passed the strengthened contract.

1. Replay the three recorded states. An input passes the original six
   checks but fails the independent context examples.
2. Use `mosaic extend` to move those two examples into a separate task.
   The new state inherits one earlier rejection. It cannot inherit a pass.
3. Exhaust all 36 reachable implementations. The best satisfies seven
   of eight checks. No one check alone is impossible. The two context
   checks are jointly impossible in this vocabulary. The handoff starts
   from a version that correctly ignores an isolated `NUL`. Its one missing
   behavior is recognizing the same literal in the presence of `/dev/null`.
4. Replay the witness before allowing another worker. Separately run
   all 288 outcomes with no cache. They agree with all 285 observed
   outcomes, establish the same minimum and rule out a hidden solution.

The [per-tree evidence](results/ruby-loop.json) includes the full table,
the partial observations and a trace with edit masks. When the search and
resolution use the same tree, use its last row. The smallest conflict
is a property of this finite set and these checks. A worker can introduce
new code. These are focused Ruby tests with small substitutes for the
surrounding application. They do not run RSpec or the complete projects.

Reproduce with `python3 -B -m bench.ruby_loop` after reviewing the archive.
The printed directory contains `revised/results/<id>/next.json`,
`witness.patch` and `report.json`. A first local trial committed its child
database before cleanup of a staging directory failed. After validating
the published database we completed the checks, changed the staging code
and repeated the entire experiment. The witness, queries, measured
outcomes and conflict agreed.
