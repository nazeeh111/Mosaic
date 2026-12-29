# Where passing programs disagree

Two implementations can pass the same tests yet disagree in use.
[The challenge command](../mosaic/challenge.py) looks for a small
call that exposes a choice. It requires an explicit answer before
turning that behavior into a check. The question is whether it finds
**useful questions** on unfamiliar code. No program receives credit for
correctness just because another one differs.

## Freeze before execution

The implementation and the two panels were prepared separately.
The implementer knew the selection criteria, panel sizes, input types,
safety constraints and the number of calibrated library tests.
Individual libraries, patches, cases and regression examples were
withheld from the implementer. The algorithm collection is public and
could be familiar. This is separation within one development effort.
It does not establish that the underlying problems are novel.

* **Libraries.** Search a preselected roster of 16 projects for pairs
  with a named function, previously passing calls and a later upstream
  regression. Keep all five calibrated pairs and record exclusions.
  Use Git snapshots of both versions, with the older tests only.
  Try automatic function selection, then the declared public API
  separately. Neither attempt receives argument hints. Compare with
  the old calls and their deterministic mutations. Repeat any apparent
  distinction and check validity against the public API. Record
  differences outside the bug separately. Only after locking the
  answers, replay later regression inputs as a diagnostic.
* **Algorithm pairs.** Start with all 40 Python pairs at the
  [QuixBugs pin](https://github.com/jkoppel/QuixBugs/tree/4257f44b0ff1181dedaedee6a447e133219fcebf).
  Nine need custom data structures and two return generators. Keep
  those exclusions visible. The 29 other pairs get no input hints
  or named target. Compare against fixed boundary inputs, seeded
  generation and literal source examples. Include misses, nontermination
  and invalid calls. Report the validity and usefulness of the first
  result separately from the best input a method happened to try.
  Check the role of common passing tests after sealing the decisions.

Use at most 128 distinct inputs per comparison, no model calls for
search or replay, and charge fresh executions and failed attempts.
Measure the two panels separately. Require the observed distinction
to survive a fresh process. Keep invalid arguments, unsupported cases,
nonrepeatable behavior and errors separate from confirmed findings.
Neither answer is automatically a reference.

The private input records below are bound by SHA-256. They contain
test material and local setup details. Reproduction requires the
original projects, not just these identifiers.

| Preregistration | SHA-256 |
| --- | --- |
| Project roster | `2855b7aa947b7b1ffd2736775b88dbd406040a555b7846b4cb5f52c57e25407f` |
| Project protocol | `3fb4bdf3accf6d074be48d8a70db15245db50536aff52cee036346db64d61d08` |
| Project scoring | `ca6a8fde8f361a7787ca75713dc744e287c1ee98a8e5aa16416371ec2dc5766f` |
| Project controls | `3aa922a8e707858907f45df0fd43118cc4c4b5e3c5fd888121205bf1c3790a0c` |
| Later input list | `2e694d14f181450f3cbc02dc56841f0fc0a8c01d113bb9a0a0871e01a2f4729e` |
| Algorithm roster | `1083352df1e1db75bee883a07eb05bf541bb71acd83917dfc6ff87ad72294013` |
| Algorithm protocol | `f5f1ed3c76baeabc465af4647d6e37a4343354d008c429367d321d963870ad5c` |
| Algorithm controls | `edea90a576e76ca53d58df4447368aa414b93ce746011f9c3a1d9f11653065ed` |
| Algorithm driver pins | `abf0454ba96ab59410ed0ece241d6ef2c0318f9a39925ad0f1cbccdcfcee9045` |
