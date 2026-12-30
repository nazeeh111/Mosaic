# Prospective transfer panel v1

Freeze before the first query. Questions are whether a fixed-budget check can
elicit an observable public behavior change missed by the earlier tests, and how
much incremental evidence it finds over simple controls. These are selected
known bugs. Results do not estimate general correctness, false positive rates,
or recovery on a random population of tasks. The synthetic local history keeps
earlier tests on both sides. The withheld tests establish ground truth only.

## Ordered convenience frame

Within a mix of small pure-Python math, data, notation, and text libraries the
order below is fixed without consulting the commits. Excluded the previous two
benchmark rosters, 16-library study roster, and explicitly excluded projects.

1. mapbox/mercantile
2. dgilland/pydash
3. jquast/wcwidth
4. jmespath/jmespath.py
5. carpedm20/emoji
6. keon/algorithms
7. mapado/polyline
8. life4/textdistance
9. uiri/toml
10. python-semver/python-semver
11. py-moneyed/py-moneyed
12. hukkin/tomli-w
13. TheAlgorithms/Python
14. astanin/python-tabulate
15. frewsxcv/python-geojson
16. savoirfairelinux/num2words
17. PyCQA/pycodestyle
18. pypa/packaging
19. jpvanhal/inflection
20. pyiso8601/pyiso8601
21. msiemens/tinydb
22. python-jsonschema/jsonschema
23. SethMMorton/natsort
24. PyCQA/isort
25. rspeer/python-ftfy
26. python-openxml/python-docx
27. mozillazg/python-pinyin
28. fonttools/fonttools
29. python-pillow/Pillow
30. jaraco/inflect

Use each project's GitHub default-history search for "fix committer-date:<2026-01-01"
ordered by committer-date descending. Freeze first 30 results including IDs in
the returned order. No name substitution, revisiting after a failed search or
hand insertion. On transient transport failure retry twice. Exclude projects
that cannot be searched. Screen by title and if necessary diff, logging
specific exclusions. No mergers, reverts, mechanical maintenance, dependency,
release, CI, documentation or test-only changes. No authentication, security,
cryptography, systems, biological, network or destructive work. Inspect at most
ten single-parent candidate diffs per project. Target 6 accepted pairs in order,
at most 2 per repository and one per public function. If fewer than 6 complete
the frame and keep the smaller panel. Review all accepted modules and tests
including imports before execution. No installing, setup, external commands
from source, remote input or automatic plugin loading.

## Eligibility

* Real upstream defect fix. A single production .py file changed (other than
  metadata), paired with a new or changed independent executable regression
  assertion in a Python test file. Same test file must have at least one
  unchanged earlier test exercising that behavior's public API. Select the
  first eligible touched top-level public Python function in file order,
  allowing a change in its direct private helper. Prefer smallest original
  test node(s) covering it in source order, retaining parametrizations.
* API accepts plain JSON positional arguments and a deterministic comparison
  on the local interpreter. Exclude required objects, callbacks, bytes, extra
  packages, file access, hardware, date/locale dependencies, or side effects.
  Small reviewed package or exact, dependency-complete subset of upstream
  files, no edits to executable source or test bytes. An unchanged local
  import path prefix or directly extracted complete definitions with source
  anchors is allowed for a pure kernel if a whole file isn't isolated.
* Python 3.13, pytest supplied environment. Earlier selected tests must pass
  on both production revisions and execute the designated function. A
  regression selection from the fixing commit must fail on the old code
  for the intended assertion or exception and pass on fixed code. Repeat
  once with a new process. Each subprocess timeout 15 seconds. Record
  exclusions, failures, wall time, CPU and counts including unsuccessful
  invocations. Do not run any challenge implementation to screen candidates.
* Before evaluating, pin selected file hashes, revisions and selectors.
  Hand the implementer only counts and hashes pending their policy freeze.
  Challenge receives earlier tests only. No late examples, tuning, generated
  gold inputs or labels. Compare under equal call budgets including misses
  and unsupported cases. Report candidate discovery separately from a
  behavioral witness independently verified against the regression.
