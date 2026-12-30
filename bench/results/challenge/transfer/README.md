# A frozen test of finding missing behavior

Mosaic commit `8de143a67cf06d63ab9f69bba81a4970222c2005` reported four
reproducible differences in six previously unseen historical pairs. Three
matched the specific defect. One candidate violated the documented input
contract. Giving the function name produced the same six outcomes.

| Case | Upstream pair | Independent grade |
| --- | --- | --- |
| 01-02 | mapbox/mercantile · parent | No shared positional function observed |
| 01-05 | mapbox/mercantile · tile | No shared positional function observed |
| 02-03 | dgilland/pydash · zip_object | The original empty input reproduced the error |
| 02-09 | dgilland/pydash · multiply | A zero factor reproduced the defect |
| 06-03 | keon/algorithms · search_range | The proposed list was unsorted, outside the contract |
| 06-20 | keon/algorithms · gcd | A negative argument reproduced the sign error |

The tool ran once per pair in automatic mode, then once with the intended
entry point supplied. Each run had a ceiling of 128 proposals and the same
earlier tests. Each mode yielded four differences, three defect-family matches
and one exact original failing call. The two unsupported cases remain in the
denominator. Automatic discovery took 220.24 seconds and named discovery
216.74 seconds on a heavily loaded host. Both observations include failures.

These are deliberately selected known defects missed by earlier tests.
The comparison evaluates finding evidence. It cannot establish repaired code,
an overall success rate, or an advantage over another search engine. The two
modes share a policy. Duplicate results across modes count once per mode.

## Reproduce

Use Python 3.13 with pytest 9.1.1, Git, and a separate checkout of the specified
Mosaic commit. `transfer.json` pins both upstream revisions, all original file
hashes, line spans, local Git commit IDs, raw comparison receipt hashes, measured
costs, and independent grades. It carries no upstream implementation bodies.

First validate the grades, then fetch and inspect the scoped source fragments.

```sh
python -I -B transfer.py audit
python -I -B transfer.py prepare ./trial
python -I -B transfer.py commands ./trial
```

Preparation fetches the listed files directly from their full upstream Git
revisions and checks all hashes before creating local synthetic Git histories.
It never installs or executes a package. For an offline cache, add
`--cache DIR` to prepare with files stored as `DIR/CASE/old/PATH` and
`DIR/CASE/fix/PATH`. The commands action prints the original twelve command
lines. Run them only after reviewing the source and using the pinned Mosaic
executable. Use the system temporary directory.

The local Git objects contain identical earlier tests on both revisions.
Later tests remain outside each Git repository under `sealed`. The `old`
and `fix` directories contain complete function and helper definitions copied
from upstream. The `early` and `sealed` directories hold complete test nodes.
Import scaffolding connects the isolated definitions. One annotation import
uses the Python 3.13 standard-library TypeGuard in place of its backport.
No third-party library setup or missing dependency is installed.

The audit action validates recorded outcomes against the predeclared grading
functions. To execute an individual recorded observation after inspecting
the reconstructed code, pass its positional arguments to `judge.py` on stdin.
For example, the empty-input case can be checked on both versions.

```sh
printf '%s' '[[]]' | python -I -B -S judge.py trial/02-03/old/pydash.py zip_object
printf '%s' '[[]]' | python -I -B -S judge.py trial/02-03/fix/pydash.py zip_object
```

## Selection and calibration

The protocol pinned a 30-project convenience frame. Six ordered projects
yielded six qualifying pairs after 124 screened positions. Prefetch extended
to 13 projects, including one unavailable repository. Search returned 324
titles across successful requests. Thirty-seven commit metadata calls were
recorded. No result after the stopping position entered the panel.

Each of two calibration rounds ran the earlier and later tests against both
revisions in fresh processes. All 48 invocations had the expected outcome.
The earlier tests passed on each revision. Each upstream regression selection
failed on the old code and passed on its fix. The independent audit checked
24 generated files, 71 verbatim spans and 12 upstream file diffs. Only the
specific observed failures are ground truth. Broader behavior can still be
wrong in a fixing revision.

## Accounting and unsuccessful attempts

| Accounted phase | Measured seconds | Known CPU seconds |
| --- | ---: | ---: |
| Acquisition, calibration, failed first collection setup | 876.10 | 41.97 |
| First full cohort, local temporary directory cleanup denied | 288.43 | 18.15 |
| Separate neutral diagnosis | 70.60 | 4.27 |
| Complete environment-corrected cohort | 436.98 | 28.11 |
| Sixteen isolated replays of emitted arguments | 17.44 | 1.25 |
| Sum of measured intervals | 1689.55 | 93.75 |

The original calibration setup used a null config that let pytest traverse
ancestors. Its 48 attempts include a timeout and 12 aborted starts. The
corrected runner scoped collection to the intended local source and tests.
All twelve initial challenge attempts exited before emitting JSON. A separate
neutral project and a plain temporary directory probe isolated the issue to
directory cleanup in a workspace-local temporary path. The complete second
cohort inherited the standard temporary directory. No policy, case, target,
order, or budget changed. There were no selective reruns.

Times sum available intervals, some overlapping. They exclude unmetered API
latency, developer time and preparation outside the instrumented commands.
Two tiny cleanup probes have wall time only. No monetary estimate is available.
All completed JSON reports recorded zero recovery model calls. The first
decoder mistakenly compared a tagged dictionary to an untagged value. Decoding
the reported tag restored the exact result against the same saved independent
replay. No challenge invocation was repeated for this correction.
