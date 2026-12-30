# When both revisions pass the old tests

Five historical fixes in unrelated Python libraries test whether a tool can find a small disagreement without being told the failing input. The two implementations are available. The later tests are withheld. The developer of the first challenge policy did not see the selected cases before the code was frozen. The evaluator selected the cases from public history and saw both versions. This is a small purposive study of text APIs.

The same **300 targeted upstream test items** passed before and after each fix in aggregate. With seven targeted items from the later suites the earlier code passed one and the fixed code passed seven. Both checks ran twice in independent processes. A single test item can include many calls. Only the specified suites and methods were run.

## First freeze

Mosaic commit `c204254e71b0cae8bb49051c64815010f48befe9`. Every arm includes all five pairs. Each has at most 128 distinct inputs per pair. The named arm receives the public API independently of the automatic result. A disagreement alone cannot establish which result is correct.

| Search | Confirmed pairs | Inputs | Comparable | Calls | Wall s | CPU s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Automatic Git comparison | 0/5 | 138* | 81* | 552* | 39.86 | 4.06 |
| Named API | 0/5 | 176* | 103* | 704* | 92.80 | 6.91 |
| Reuse old arguments | 0/5 | 275 | 163 | 1,100 | 33.15 | 2.28 |
| Mutate old arguments | 2/5 | 392 | 164 | 1,568 | 35.18 | 2.36 |

\* First-freeze call counts and observations cover only returned measurements. Wall and CPU include unsuccessful commands. Automatic selection requested an explicit function three times, produced one inconclusive result and one search without a difference. The named pass timed out once, produced one inconclusive result with two unstable observations and three searches without a difference. The timeout left partial work unmeasured. The two Git comparison arms together took 141.19 wall seconds and 12.95 CPU seconds including the wrapper.

The two comparator arms share extraction costing 17.88 wall seconds and 2.02 CPU seconds. They know the API name and reuse the old tests at runtime. One pair had no traceable top-level calls. Replaying observed arguments produced six unavailable and 106 both-raised observations. Mutation produced one unavailable and 227 both-raised. Both mutation differences repeated in eight fresh processes, costing 13.24 wall seconds and 0.97 CPU seconds including the wrapper. Neither matched the exact independently preselected later input. Both comparator arms including extraction and fresh checks took 100.95 wall seconds and 7.77 CPU seconds combined.

## Tracing the older tests

At [the second freeze](https://github.com/nazeeh111/Mosaic/commit/8de143a67cf06d63ab9f69bba81a4970222c2005), both automatic and named tracing rediscovered **the exact two-character input in the preselected mslex regression**. The other four pairs yielded no verified disagreement. This is one unique case, counted once within each arm. The returned input came from the search outside the example set. It survived eight direct calls in fresh processes and both CLI replays. The prior supplied checks had already established the expected behavior on that input.

| Search | Confirmed pairs | Inputs | Comparable | Calls | Wall s | CPU s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Older tests, automatic target | 1/5 | 640 | 461 | 2,564 | 376.01 | 19.30 |
| Older tests, named target | 1/5 | 384* | 205* | 1,540* | 567.94 | 21.98 |

\* Counts exclude two failed named commands. Their elapsed time is included. The Mistune probe timed out and Python-Markdown's named wrapper was never observed. Automatic selection chose the declared API on three of five pairs. It reached an escaping helper on each Markdown library. All five automatic traces covered 300 passing old test items in total. Three named commands returned trace counts covering 269 items. Neither arm received an input hint or later test. There were no retries. The original mutation comparator still separated more pairs.

Both tracing arms together took 984.54 wall seconds and 45.02 CPU seconds including failures, Git checks and orchestration. Verification took another 58.18 wall seconds and 4.27 CPU seconds. This replay used the development panel after the implementer saw aggregate first-freeze results and some repository paths. The follow-up changed the search policy, timeouts and one pair's test-only dependencies. This comparison cannot isolate the contribution of tracing.

### Separate supplied-input check

Only after sealing both first-freeze runs did the evaluator pass one preselected later input per pair to `--input`. All five separated. One differed solely in exception type. An independent direct call in four fresh processes per pair checked the observations and the later expectation. The evaluator chose that answer with `--accept` and generated one `--test` file per pair. Each regression failed by assertion on the old implementation and passed on the fixed one, twice per side in alternating order. The 20 independent test runs were additional to Mosaic's 15 internal test checks. Supplied calls, export and independent checks took 257.56 wall seconds and 21.62 CPU seconds combined. This measures the workflow after a reviewer knows the failing example. It earns no automatic discoveries.

### Costs and limitations

The original controls cost 222.17 wall seconds and 15.85 CPU seconds including a missing dependency and a rerun after normalizing path prefixes in test IDs. The supplementary pytest fixture validation cost 171.37 wall seconds and 15.66 CPU seconds including two failed setup attempts. The first-freeze measurements, comparators, supplied checks and setup totaled 893.24 wall seconds and 73.85 CPU seconds. Including the second search and verification gives **1,935.96 wall seconds and 123.14 CPU seconds**. The host was busy. These are sums of elapsed command intervals, with child CPU where collected. Discovery of repositories, acquisition, manual selection and review, and development time are outside those clocks. No automated comparison, test or grading process made model calls. Compute prices are unknown.

## Rebuild without importing repositories

Use Python 3.13.2, pytest 9.1.1, Git and a clean work area. The historic runs used macOS. Keep [the original receipt](library.json) next to [the source-free builder](library.py). [The profile receipt](library-profile.json) contains the plan, outcome seal and verified counts. Hash each nested record as sorted compact UTF-8 JSON plus a single newline to recompute its commitment. The first command prints download instructions. Inspect the URLs before running those commands in an empty directory. The fixture builder reads selected regular files directly from the archives, validates file hashes and checks both local Git IDs. It does not invoke the upstream packages or their tests.

```sh
mkdir cache
python3 library.py pairs > fetch.sh
cat fetch.sh
(cd cache && sh ../fetch.sh)
python3 library.py pairs --cache cache > first.sh
python3 library.py profiled --profile --cache cache > supplementary.sh
```

Inspect all trusted source and intended tests before running any generated command. Run in an isolated environment with no secrets or network. Install the relevant Mosaic revision into the test interpreter first. The scripts list all automatic commands in roster order followed by all named commands. The commands use the receipt’s full local commit IDs. The Git names `before` and `after` resolve to those IDs. Redirect each CLI's output independently and retain nonzero exits. For example, in the first case directory use `mosaic challenge --git before after --budget 128`. A supplementary run adds each old test via a repeated `--pytest` option. A named arm adds only the corresponding `--call`. The profile commands use a 128-input budget and JSON output. The original invocations used this same default budget and captured nonterminal JSON. The profiling wrapper allowed 1,200 seconds per comparison. Run each arm at its own revision.

### How to check the fixtures and controls

The receipt lists each included GitHub repository, exact earlier and fixed upstream revisions, Python package prefix, API, old selectors and later selectors. The study screened a fixed roster of 16 libraries for a public behavioral fix with a new case, a shared Python function, JSON-callable inputs and feasible local tests. Eleven did not qualify. It excluded native extensions, custom objects, security fixes, and fixes without suitable new checks. It does not estimate general library coverage.

For each snapshot keep the package's Python files except `__main__.py`. Pair both with precisely the same old test and support files. Runtime dependencies are identical on both sides. One supplementary pair adds the two original test-only dependencies on both sides. Its original Git pair remains unchanged. The receipt's local IDs describe deterministic fixture commits. The upstream IDs describe the real historical changes.

To check independent controls, prepare fresh copies for each version with its matching package source. Use the supplementary dependency set for tests. From the earlier archive select the test path and the support files identified by the builder. Use the fixed archive's test path and support files **only** for the later controls. No mixed test directories. For old and later checks choose respectively the receipt's `public` and `later` selectors. `*` means the entire targeted file. Convert each other dotted selector to a pytest node by joining components with `::` after its test path. Add the copy root and its `src` directory to the isolated interpreter import path and disable third-party pytest autoload. The original calibration used unittest for four suites and pytest for one. The supplementary setup independently matched all 300 old identities via pytest on both versions. Repeat with reversed version order.

### Comparator recipe

Profile the earlier tests against the earlier package. Keep positional argument zero at calls to precisely the selected code filename and function. Keep exact strings of at most 256 characters. Direct replay uses the first 128 unique strings sorted by length then lexical order. Other parameters take their defaults. For mutation use the shortest 16 unique observed strings of length at most 96. At each position duplicate or delete one character. Separately add one character from the observed alphabet at either end. Remove observed strings and duplicates. Rank by SHA-256 of the byte prefix `mosaic-library-mutation-v1`, a zero byte and the UTF-8 candidate. Keep the first 128. Test both versions in fresh processes in forward and reversed order. Count equal repeat observations, excluding unsupported encodings and counting at least one return as comparable. Recheck each difference by itself on each side twice.

For the supplied workflow only, choose an input independently from the listed later tests, check the corresponding public function under its default arguments and compare to the later expected value or exception class. The earlier tool used the explicit JSON argument array with `--input`. Follow the emitted replay with the reviewer-approved `--accept ID --test test_review.py`. A helper-based Markdown test strips surrounding output whitespace for grading. The exported check retains the full observed result. Raw test inputs, outputs, source, patches and machine-specific paths are deliberately absent from this receipt. It supports independent reproduction from the public history. The recorded commitments alone cannot prove execution.

## Screening record

Each case ID uses zero-based indices into the following roster and the matching project’s commit search ordered by descending commit date. The query was `fix committer-date:<2026-01-01` with up to 40 results per project. Results were inspected for a suitable first-parent revision and an applicable new targeted case. A fresh GitHub query can return different ordering. Use the pinned upstream commits in the receipt for reproduction.

| Index | Repository | Disposition |
| ---: | --- | --- |
| 0 | pytoolz/toolz | Custom iterator or callback requirements, or no suitable regression |
| 1 | smoofra/mslex | Included |
| 2 | wimglenn/pytimeparse | Unavailable at registered address |
| 3 | hukkin/tomli | Included |
| 4 | jaraco/jaraco.text | Documentation, packaging, compatibility or custom types |
| 5 | Suor/funcy | Version-specific or custom object APIs |
| 6 | lepture/mistune | Included |
| 7 | simplejson/simplejson | Native extension, security or compatibility changes |
| 8 | zopefoundation/roman | No new regression for the relevant change |
| 9 | dpranke/pyjson5 | Included |
| 10 | wireservice/agate | Table objects or extra dependencies |
| 11 | Pylons/webob | No eligible regression with JSON arguments |
| 12 | python-babel/babel | Locale data, custom types or nonlocal test needs |
| 13 | pygments/pygments | Lexer objects or generator outputs |
| 14 | python-markdown/markdown | Included |
| 15 | pallets/markupsafe | Native extensions, custom types, security or metadata |
