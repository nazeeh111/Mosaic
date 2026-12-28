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
