# From executions to a patch

Mosaic takes a Git commit, a list of editable paths, named checks and
snapshots of attempted changes. A snapshot is a complete mapping of those
paths to UTF-8 text or absence. It can be the middle of a run. The harness
compares content, so identical attempts can share a measurement while the
ledger retains every origin.

## The search space

[edits.py](../mosaic/edits.py) represents a change as a replacement of a
half-open interval of the original file. It aligns lines first and splits
small, equal-height replacements into word, whitespace and punctuation
runs. Other blocks stay together. Whole-file creation and deletion exclude
other edits to the same file. Overlapping intervals and competing insertions
at the same point conflict. Mosaic rejects a decomposition that cannot
reconstruct every input byte for byte.

Each bit in a candidate mask selects one edit. Bits have meaning only in a
particular search. The tree ID hashes the entire editable content. Hard
path requirements are checked again on rendered bytes because two selected
edits can cancel. Paired opening and closing delimiters can move together.
Approximate Python name dependencies suggest providers. They can be wrong
and never establish success.

Two bounded transformations extend the observed vocabulary.

* **Undo an embedded change.** A small donor edit may also occur inside a
  larger conflicting replacement. Require interval containment, one
  occurrence of the replacement text and a matching two-word context
  on one side. Restore the corresponding original text inside the larger
  edit. The report records both origins. A common regression can thus be
  removed without losing the surrounding repair.
* **Exchange expressions.** Find complete Python conditions or return
  expressions in different rewrites of the same function. Require a
  shared argument in the controlling condition and compatible expression
  roles. Try substitutions between donors that pass complementary checks.
  Rank limited neighbors by argument overlap and textual distance. This
  is a proposal heuristic. Only execution can validate the result.

Both transformations are single-level, capped at 64 alternatives apiece.
The search is consequently about a finite vocabulary. A missing edit or a
different decomposition can change what is reachable.

When all checks have at least one passing witness and two adaptive
proposals otherwise tie, current recovery prefers touching fewer source
characters, counting removals and insertions. This replaces edit-index
order as the first tie breaker in that situation. It is a preference
for a smaller change with the same support. A shorter patch can still
be wrong. See [the Django worktree replay](../bench/REBASE.md#recovery-from-live-worktrees).

## Partial file observations

A fragment has no values for unobserved paths. Its source identifier
covers only the files it actually supplies. To compare a fragment with
a complete program, take the edits to its files and discard every other
edit. If no input or base has that exact projection, the file versions
can contribute something new together.

The [file replacement step](../mosaic/fragments.py) considers at most
16 fully measured original programs, including the base, in decreasing
order of checks passed. It replaces every edit on the observed paths
and keeps the remaining files intact. For distinct new observations
on disjoint paths it also tries the most recent compatible group first.
The rank uses encounter order for recency. It considers overlapping
alternatives individually. A fragment that merely repeats part of a
complete input comes last. Dependencies and conflicts still apply.

Adaptive search tries up to eight such proposals, capped at half the
budget rounded up. Any unused budget remains available to ordinary
search, which can split a fragment into smaller edits. Each complete
candidate must run the tests. Peer imports, contract extensions and
audits preserve the distinction. This is also why a collection of
fragments alone cannot prove every original agent failed.

## Learning which files to combine

`mosaic rescue` and `mosaic recover --method separate` try a small
number of joint experiments. For each check, compare pairs of programs
where only one file changed. A changed result implicates that file.
Any disagreement between two programs keeping its edits fixed rules
it out. Grouping by the edits inside and outside each path computes
both tests without materializing every pair. Only checks that ran can
contribute. Recompute the associations after each experiment.

Keep the choice with the most observed passes for each group. Where a
whole version has never worked, try a single edit that has only appeared
inside larger changes. Count how many distinct local versions contain it.
Try higher counts first, then unseen pairs among the first 32 edits.
When a check never passed and has no association, try these reductions
on other files too. Test the combined program, obeying ordinary edit
conflicts and dependencies. This first rule runs for up to four proposals.

A new check may pass after several files changed together. In that
case, consider every file whose local choices are consistent with the
answers so far. If the same local choice passed and failed, that file
alone cannot explain the answer. A single remaining file can supply a
working choice. With several left, try to split them. For instance,
replay the passing versions of A and B with failing versions of C and D.
If the check passes, C and D cannot explain it individually. A failure
rules out A and B instead. Other files can test new changes in that same
program. An interaction might ultimately rule out every single file.

For proposals five through 64 the planner tries these splits, subject
to the overall budget. A fixed choice or dependency may prevent a
balanced split. With explicit isolation it continues the earlier
reductions on disjoint scopes. Each time a proposal is unavailable,
ordinary search can use that turn. The schedule counts distinct proposed
programs even on a cache hit. Only a fresh evaluation consumes budget.
This lets ordinary `rescue` replay a prefix and continue where it stopped
on the same inputs. Version 1 of the report used just the four-proposal
rule. Version 2 advanced its schedule only on fresh work. The audit keeps
both policies available for replay of older reports.

These associations never authorize a skipped command, a cached answer
or a proof. The [four-proposal study](../bench/SEPARATION.md) and
[longer comparison](../bench/LOCATING.md#results) include failed searches
and controls that know the real test assignments.

## When a replay costs more than a repair

The [quick policy](../bench/QUICK.md) starts with the base. It uses
the edits in every submitted program, even when it has no verdict for
that program. In an existing Python file, if every edit falls inside
a top-level function or ordinary method, these can be tried separately.
Otherwise, treat the complete file as one region. Grouping changes
the schedule only. It cannot make a partial test authoritative.

For each region, rank edits by the number of distinct submitted trees
containing them. Interleave each edit with compatible pairs formed with
earlier edits, up to 32 edits. Test one choice from each region in a
single program. When there is only one region, give the first two
submissions a chance before trying reductions.

A passing result may have just one winning local version. In that model
a second pass with a changed version rules out its region. Use this
to repeat half the possible positive choices and spend the remaining
slots on new trials. If no unique winner explains a check, fall back
to the weaker single-region hypothesis. If the resulting program is
invalid or already seen, try keeping only unambiguous regions, then
try all new choices. Ordinary search can still take the turn. A test
may depend on several functions or have many passing implementations.

This borrows from [batch testing in continuous integration](https://arxiv.org/abs/2308.13129).
Mosaic mixes fragments within a candidate and uses the individual check results to
inform different regions. Counterexamples can change the schedule,
but only actual observations establish that a program passes.

## Separate useful edits from regressions

`mosaic recover --method intervene` and [worker experiments](agents.md#ask-for-an-experiment)
use [the same rule](../mosaic/intervention.py). Imagine two agents each
make a useful change bundled with a regression. One test of half of each
bundle can distinguish both pairs at once. The next program keeps the
useful halves. No labels identifying the responsible files are needed.

For every edit, record a column of bits indicating which fully measured,
admissible programs contain it. For every check, record when it differs
from the base. The same column may explain a restoration, a regression
or both. Keep the whole group for a restoration alone. For each mixed
group, try half its edits in the same experiment. Recompute columns after
the verdict. Only actual executions count toward a solution. Deferred
checks, unmatched columns and empty columns supply no evidence here.

A limited guarantee explains when this helps. Assume every check is
constant or determined by the presence of one edit, every combination
can run, a solution exists, and every initially failing check changed
at least once in the starting measurements. Each required edit then
has a nonempty column and so does any forbidden edit grouped with it.
Every split at least halves each mixed group up to rounding. Within
`ceil(log2 k)` experiments for a largest mixed group of size `k`,
each useful group is free of forbidden edits. One further trial suffices.
The bound assumes enough budget, complete deterministic verdicts and
the planner's size and step limits. The implementation caps this rule
at 32 new or replayed search programs before falling back to the usual
planner. A worker probe has a smaller budget.

Multiple edits can interact, a check can be flaky, and edit dependencies
can prevent a split. The rule then proposes experiments heuristically.
Even a clean signature is insufficient to accept a patch or claim a
cause outside the measured contexts.

## When no attempt improves a single check

A test can need two changes at once. A successful test on one patch
might also require *omitting* part of another. When the inputs gain no
check over the base, ordinary recovery and `mosaic rescue` can try
[complementary programs](../mosaic/interactions.py) automatically.
The automatic trigger needs at least four edits and two initially
failing checks. Custom planners, explicit guidance and quick history
search have separate policies. `--method intervene` also tries this
approach on smaller tasks and after single-edit experiments stall.

Start with the base and the union of observed edits, when compatible.
Otherwise consider the most different pair among the base and up to
32 distinct valid submissions in mask order. Changes in a conflict or
a dependency can move together as one group. This defines two choices
for each group. A program switches any subset of them. Partial verdicts
and programs outside this family cannot teach it a rule.

### Learning arbitrary two-group checks

Give each group a column of binary choices. Construct columns greedily
so **every unordered pair differs on a different set of rows**. Measure
the endpoints, each row and its complement. For example, with columns
`00`, `01` and `10`, two groups differ on just the first question, two
on just the second, and the remaining pair on both.

For every pair, tabulate the observations with neither, either or both
groups switched. Opposite answers for the same setting eliminate that
pair as a complete explanation of a check. So do four failing settings
if a passing assignment is required. A program is supported when each
surviving explanation has a measured pass at the proposed setting.
Forbidding one setting on two groups gives a clause with two literals.
The solver follows implications to find an assignment. It can stop
before identifying the exact pair if the surviving explanations agree
on a program to try.

Why does the schedule work? Assume a deterministic check depends on
at most two groups. If it genuinely needs both, rows that choose
different options for the two groups have a recognizable signature.
When the endpoint verdicts agree, at least one member of a separating
row and its complement changes the verdict. When the endpoints differ,
a separating row and its complement give the same answer. Otherwise
the check would depend on only one group. Thus a genuine pair has a
unique signature. A one-group check is identified by its column and
the base verdict. Each pair sees all four settings, so the table is
fully known by the end of the schedule.

If every program is admissible and runs, both endpoints are available,
all checks meet that assumption and a common solution exists, the
schedule plus one proposal suffices. Starting with the base measured,
the bound is `2d + 2` additional programs for `d` rows, before reduction
and confirmation. The greedy construction uses 11 rows for 32 groups
and 15 for 96, the implementation limit. The [tests](../tests/test_interactions.py)
check all column counts through 96 and compare the solver with brute
force on all 4,096 combinations of three two-input tables. Broken
programs, unavailable verdicts, broader dependencies and resource limits
can invalidate the bound.

### Letting one check teach another

When a check contradicts every pair, try a different hypothesis.
[Learn a conjunction](../mosaic/conjunctions.py) of up to three
requirements per check, each asking for one option in a group. Keep
every such rule consistent with measured answers. If all surviving
rules for one check require a particular choice, remove rules for
other checks that require its opposite. Repeat as long as this
propagation narrows the possibilities. A contradiction stops this
heuristic, leaving the other search methods available.

Test a program likely to separate remaining explanations. For each
distinct family, count the fraction `p` predicting success. Prefer
large sums of `p(1-p)`, half the disagreement probability for two
independent uniform draws. Use predicted passes to break ties. Try
the scheduled questions and a bounded, reproducible sample of other
combinations with the inferred choices held fixed. The report records
the number of alternatives, the affected groups and the actual result.

This wider heuristic handles up to 32 groups and 128 checks. It can
ignore an unmodelled check while selecting an experiment. The real
verifier still has to pass it. No inferred rule justifies eliminating
a program from exhaustive search, accepting a repair, or certifying
that no repair exists. The [migration demo](../examples/migration.py)
exercises the two-group case from ordinary patch files.

## When a failing test reaches new code

A check may validate a parser, then a conversion, then an output path.
If the parser is broken, a trace can say little about the rest. A
different program might reach the conversion for the first time and
still receive exactly the same verdict. That difference can guide a
third program before any check passes.

With coverage enabled, [the planner](../mosaic/trace_map.py) can profile
the base when no submitted program gains a check. It maps executed
lines to editable files, using individual Python functions or methods
when the changes can be split cleanly. It translates those line ranges
after insertions and deletions. Unseen code may still matter. Test
setup, dynamic dispatch and other threads can hide dependencies.

1. Join edits reached by one failing check. Prefer small regions. Skip
   broad links across existing groups and cap each group at six edits.
   Include passing guards whose visits fit in the same group.
2. Keep a local choice that has passed all its assigned checks. In an
   unresolved group prefer a choice that changes the part seen in
   earlier failed executions. Combine these questions into one ordinary
   trial. If two programs with the same local choices disagree on a
   check, stop using that group for this proposal.
3. If the trial fails while some regions remain unseen, trace it and
   expand the possible dependencies. A passing observation that shares
   an earlier failing projection invalidates that avoidance hint.

The map phase needs at least two failing checks, four to 192 source
edits, and two regions. It tries up to eight programs subject to the
remaining budget and uses up to four profiles. The ordinary transfer
planner can spend more profiles outside a live worker. Every profile
must agree with an ordinary run before providing a hint. Failed
proposals, the trial exposing a new region, and the resulting choices
are replayable in `report.json`. Only ordinary executions establish
outcomes. The map can neither justify pruning nor certify impossibility.

### One test can hide a sequence of defects

When only one check fails on the base and no input gains it, Mosaic can
[follow that test](../mosaic/trace_map.py) through changes of execution
path. This works with just sets of visited regions. The tracer need
not observe variable values or the order of calls.

Imagine a check verifies parsing, conversion and formatting in that
order. Suppose it currently reaches conversion, then stops. Change one
edit in a region it visited. If the check now stops in the parser,
try the remaining regions from the earlier program. If instead it
visits the formatter for the first time while still reaching both
earlier regions, retain the change and try that new region. Both
outcomes may have identical pass counts.

There is a simple bound under a narrow assumption. Suppose the check
executes a fixed sequence of independent assertions, stopping at the
first failure. Each assertion requires one setting of a different edit.
Tracing reveals exactly the visited prefix. All settings are runnable
and the other checks stay constant. Flipping a correct earlier setting
shortens the prefix, proving all the original settings through that
point correct. Flipping the first wrong setting extends the prefix or
finishes the repair. Each experiment therefore settles at least one
previously unresolved choice in this model. With enough budget, at most
one proposed program per edit suffices. This includes the final attempt
and excludes observations of the starting programs and confirmations.
[Exhaustive small tests](../tests/test_follow.py) check all 3,976
orders and nontrivial answers for two through five edits, starting
with both endpoints measured.

Real traces can revisit shared helpers or enter irrelevant branches.
The heuristic stops on equal or incomparable sets, unstable traces, a
changed guard verdict or an invalid edit. It cannot exclude anything
from subsequent search or establish that no solution exists. Offline
search can use up to 16 profiles for this path, including the first.
A live worker still has a limit of four. Ordinary transfer search
can spend more profiles outside a worker.

On a miss, an observed strict extension breaks a tie **only** when
the ordinary pass and failure sets match the selected witness exactly.
The closest measured failure and the size of its incompatible set keep
their usual interpretation. The handoff reports the check and locations
of edits in newly reached regions. Reaching more code can also mean
taking a wrong branch. Mosaic never gives it credit as a passing check.

## Joining isolated checks

Consider two commands. One covers the reader and the schema. The
other covers the writer and the schema. The reader check has passed
on one worker's snapshot. The writer check has passed on another.
They may have used different schemas. A union of everything they
edited could silently replace one of the passing inputs.

For a command with an explicit `isolate` list, [evaluation](../mosaic/execution.py)
constructs a new checkout with only the listed candidate bytes
overlaid on the commit. The unlisted files are the same on every
invocation. Under the task's deterministic execution assumption, two
snapshots that agree on those bytes give the same command input. This
property comes from the physical checkout. Neither past correlations
nor coverage on a particular run establish it.

[The join](../mosaic/factors.py) groups commands by the editable
locations they cover. For each group keep the observed choices on which
all its checks passed. An unmeasured check cannot support a choice.
Join these tables on the edit masks of the files they share, starting
with the smallest table. Agreement includes the decision to **omit**
an edit. Thus a worker using the original schema cannot support a
join with a different schema. Different edit recipes for identical
content can prevent a join. Command reuse separately compares content.
Try unchanged files outside these groups first, then choices from
other high-scoring programs. Check the normal conflicts and path
requirements before proposing a tree.

Each side and intermediate table retains at most 128 choices during
combination. Unscoped paths have at most 16 alternative assignments.
Adaptive search gives this step at most four new programs and at most
half the proposal budget rounded up. A candidate still has to pass
the full contract. If no join works, ordinary search can continue.
A missing join never proves exhaustion. These are standard database
join and memoization ideas applied to recorded work.

Only `--reuse` enables sharing. A shared answer links directly to the
earlier command, its recorded outcome, input program and measurement
identity. [The ledger](../mosaic/ledger.py) checks those links and
detects contradictory answers across otherwise different programs.
[Audit](../mosaic/audit.py) checks the replay, cost and fresh
confirmations. If the same isolated input produces opposite answers
in certification, the grade is inconclusive. A proposed fix still
needs a separate acceptance suite.

## What failure teaches

For each eligible measured mask `m`, `P(m)` is the set of checks it
passes. For one check and a passing witness `p`, form the set of differing
bits `p XOR f` for each observed failure `f`. A hitting set of these
differences picks literals that distinguish `p` from every failure. A
selected bit is required present when it occurs in `p` and required absent
otherwise. An absence can explain why a majority edit is harmful.

For example, one attempt fixes the offset and changes the return type.
A second fixes the count and makes the same type change. A third
observation, the unchanged base, still has the right type. The three
columns can favor both fixes and the absence of the shared change. The
[offline example](../examples/quickstart.py) checks the proposed bytes.

[diagnosis.py](../mosaic/diagnosis.py) retains small explanations.
[search.py](../mosaic/search.py) joins consistent ones in a bounded beam,
also proposing overlays, removals, inversions and unexplored interactions.
For a nearly passing tree, an available missing binding is worth trying.
When two measurements differ by one edit, their change in check results
is evidence about that edit with other edits held fixed. The paired
strategy rewards effects on still-missing checks and penalizes damage to
checks already passing. The adaptive strategy uses this estimator when
coverage permits. Effects can depend on context. Every rejected proposal
is another row in the next decision.

The [engine](../mosaic/engine.py) first checks the base and replays all
distinct donor trees if the base fails. It charges a query for a newly
measured additional tree. The same tree reached by two masks is measured
once. After a first success it can spend the remaining budget on deleting
edits. A successful deletion restarts reduction. A single-deletion minimum
is local to the permitted removals and wrapper pairs. A smaller distant
solution may exist.

## Reusing failed comparisons

Two programs differing by one edit offer evidence about its effect.
If one gains a check and loses none, give that side a vote. Require
complete measurements, admissible edits and no other change on the
same line. Opposite directions in separate contexts on one task cancel.
The [memory](../mosaic/experience.py) identifies a pair by the path
and both full line contents, in sorted order. This lets an edit shift
position or reverse direction. Blank, ambiguous or multi-line changes
are excluded. Only a distinct task with a different editable base can
contribute. Matching the signature requires a local edit.

For each match, subtract opposing votes from supporting votes and divide
by their total. A contrary strict comparison in the current task vetoes
the preference. Rank by the sum over selected edits, breaking ties in
favor of fewer edits. Try at most eight guided proposals and at most
half the budget rounded up. Current tests decide every outcome.
[The experiment](../bench/EXPERIENCE.md) records regressions as well as
improvements. [The archive screen](../bench/RECURRENCE.md) explains why
this option is most promising for repeated work on the same code.

## Following an interface change

With `--propagate` two distinct versions can point at a missing edit.
The [Python rules](../mosaic/propagation.py) try a new default on a
matching forwarding function or reuse a later return under a repeated
guard. At most 16 new edits enter the vocabulary. A wrapper edit
requires a compatible implementation of the called function. Location
votes for a guard are recorded separately from source contributions.
Reusing a return in the base can therefore have zero donated bytes.
Neither a name match nor a repeated condition guarantees equivalent
semantics. [A stronger check](../bench/PROPAGATION.md) rejected one
of the first two solutions and exposed a second useful proposal.

### When the base has no coordinates inside a new block

When two inputs change the same span, Git can see an indivisible conflict.
The span may even be a file that both workers added. With `--propagate`,
[compare the two replacements directly](../mosaic/projection.py) when
the inputs agree on every other edit. Transfer one of two to eight local
differences in either direction. Record the two donor edits and the
replaced interval in the host. The search gives this move priority when
each input passed a check the other measurably failed. A deferred check
cannot supply either side of that evidence. The wider vocabulary remains
available to ordinary search.

Consider two patches adding `left = 0` and `right = 1` versus `left = 1`
and `right = 0`. Neither can be combined with the other at its original
coordinates. Direct alignment makes both `1,1` and `0,0` testable. The
joint choice still has to pass. The rule compares at most 64 eligible
pairs among at most 128 distinct complete inputs, with at most 4,096
characters per replacement. It shares the cap of 16 new edits. It skips
unmatched contexts and can miss combinations needing several transfers.
This rule entered in propagation version 5.

### An override can hide a correct operation

When two attempts replace the same empty customization method with
a literal method call on its argument, they can agree about the operation
and still both choose the wrong place. A subclass may never call that
implementation. Version 6 of `--propagate` tries the operation just
before the class dispatches to the customization method. It requires
a matching first literal string, one direct call through the same
receiver name, and a preceding operation of the same kind on the same
local name. The original method stays empty. Other edits that would
replace its body conflict with the move, even in fallback search.

When a check is missing across the observed inputs, search prefers
a version guarded by a field declared on the class. Two inputs can
support a location even if only one contributes the transferred code.
This is a syntactic hypothesis. Aliases, dynamic dispatch or an option
already registered by a subclass can defeat it. Test a custom subclass
as well as the ordinary path. See the [comparison](../bench/HOOKS.md).
Older reports replay with the operations available at the time.

### Combining categories without skipping the rest of a function

One edit can return early for a single category. Another at the same
site may name a different category or a larger set. When two measured
versions each pass a check the other fails, the [guard rule](../mosaic/guard_scope.py)
can prioritize their union. Both checks must have run on both versions.
The vocabulary can also be used by other policies without the priority.

Two bare early returns can share a membership test. An early return
and a larger exclusion can also describe a narrower edit. If the base
first writes a literal and a following conditional writes to the same
target, guard only that first write. This preserves later calculations.
The receiver and the category literals must come from the two original
edits. A larger exclusion may apply an upper- or lowercase conversion
if its constants already have that case. The inferred selector can
still be wrong on other inputs. A matching target syntax also cannot
prove that two assignments reach the same object. Both origins are
retained for audit and attribution. [The evaluation](../bench/GUARDS.md)
tests narrower and wider alternatives separately.

## Combining competing function bodies

With `--compose`, Mosaic can work with two entire Python implementations
that Git cannot merge. The [composer](../mosaic/composition.py) groups
versions that change just one file and agree on the header, docstring,
indentation and surrounding source of a top-level function. If the
file is new, it must contain a single function definition. For an
existing file the surrounding source must also agree with the base.

Five rules can produce another file.

1. Copy a leading conditional with a single return into the start of
   the peer body. Leave the original alternative branch behind.
2. Use a call on a parameter, such as `text.strip()`, to normalize that
   same parameter before the other implementation consumes it.
3. Transfer a strict or inclusive comparison operator between expressions
   that compare in the same direction against the same parameter or
   integer. Keep the host's expression on the left.
4. When the functions differ at one expression, the
   [local rule](../mosaic/local_choice.py) descends to the smallest
   enclosing expression where they differ. It tries a conditional
   expression using a test shared by both functions outside that change.
   The test may inspect an unchanged parameter directly, negate it or
   compare it to a small constant. A change to a literal can use a name
   from its nearest enclosing expression. The rule considers at most
   128 ordered pairs with shared conditions and up to three tests per pair.
5. If one implementation uses a parameter at a site and another adds
   or subtracts a second operand there, try treating that operand as
   a lower or upper limit. For example, `count` and `count + step`
   suggest `min(step, count)` and `max(step, count)`. The second operand
   must be an integer literal or another unchanged parameter. Version 4
   inspects up to 128 ordered pairs with a possible displacement. It
   skips operations whose built-in name has a known conflicting binding.
   The bound comes first so that equal arguments of different types
   keep the bound's type. Tests must establish that the new operation
   is appropriate. Neither parent needs to produce the right value on
   every example.

The fourth rule reparses the new code. It substitutes each side of the
conditional at the recorded syntax location and compares the entire
function tree with the corresponding parent. Both comparisons must
match. This checks syntactic projections. It cannot establish that the
condition always selects correctly or has no side effects. Leading
guard transfers and choices inside expressions share the same early
priority for complementary failures. Version 3 adds these local choices.
Audits replay versions 1 through 3 using their original rules.

The donor operation must overlap added text. The result records the
host edits and the supplying edits from the donor. A strictness change
can replace an entire host edit. Version 2 keeps the host as evidence
for the proposal and lists those edits in `overwritten`. It gives them
no contributor credit for that replacement. The audit can still replay
version 1 reports using their original attribution. A full-file
alternative conflicts with every other change on that file. Contributor
counts apply to this recorded derivation. Several paths through the
same inputs could yield identical bytes.

The search considers at most 64 full snapshots, 32,768 characters per
file, 16 operations per eligible function and 48 alternatives in total.
Hosts take turns. For the early adaptive proposals both donors must
have a measured pass. A guard also needs a check unique to each donor.
A pair covering all checks gets first priority for a guard, then the
search prefers the host with more passes. The early proposals share
up to eight slots with partial file observations, within half the
budget rounded up. Ordinary search can still try other generated
alternatives. A pair's combined check count never supplies a verdict.

### Learning from an unsuccessful trial on one program

Starting with composition version 5, one distinct complete snapshot can
supply a first experiment. It must change just one Python file of at
most 32,768 characters. Mosaic considers up to eight parseable changes
to expression contexts absent from the base. It uses file order,
tries +1 before −1, and can change comparison strictness. For a
change to one identifier, it also builds possible local choices and
limits with the same two-body algorithm. The set of alternatives is
fixed up front so replay and bounded exhaustive search see the same
programs. The 48-alternative cap still applies.

A full observation updates the early search. If the trial fixes no
previous failure, this stage moves on. Otherwise it tests the derived
alternatives, preferring a choice when the original and trial together
cover the checks and a limit when they do not. The decision records
which earlier trial motivated it and which new checks passed there.
The ordinary planner can also try any remaining admissible alternative
when the early stage ends. A candidate generated from a single source
never supplies a second worker, a second original or a free verdict.

## Transferring edits with per-test coverage

With `--coverage`, a separate pass can use the same base and failed
snapshots as the normal search. Profiles are eligible only when the
instrumented batch has exactly the same outcomes as the ordinary one.
A separate cache key keeps line evidence out of normal verdict reuse.
Only fully observed rows compete for the first 32 slots, ordered by
passing check count and mask. The profiler skips candidates with no
complementary partner. It also skips profiling entirely when selection
or a retained success already solves the task.

For versions A and B, let L be the checks only A passes and R the checks
only B passes. Cluster their symmetric difference by file and split at
gaps of more than two newline characters. Map each cluster to the
corresponding lines in both versions, including prior insertions and
deletions. Union the two sets of visitors.

If only L intersects the visitors, try transferring A's complete choice
for the cluster into B. Use the reverse direction if only R intersects.
Where the sets overlap or neither has evidence, abstain on that cluster.
Try grouped transfers with common supporting tests and unions of these
changes. Rank by predicted coverage, then fewer unmet checks and
smaller changes. The ordinary conflict and dependency checks still
apply. The [implementation](../mosaic/influence.py) emits a source
mask, destination mask, changed bits and supporting checks, so an offline
audit can reproduce the choice. Coverage cannot prove lack of a
dependency. No candidate is removed from ordinary fallback on this basis.

## What a result establishes

| Evidence | Interpretation |
| --- | --- |
| Base passes | No failure reproduced under the current contract. |
| Input passes | Selection or recovery of an earlier snapshot. |
| Recombined tree passes | Candidate for review. The CLI reapplies its exported Git patch and checks it twice by default. |
| `new_over_failed_pool` on a report | The candidate differs from all supplied inputs, all were measured and none passed the search checks. |
| `new_over_failed_pool` on a certification receipt | Also passed a separately supplied command set, with negative control, input replays and fresh confirmations. |
| `cross_run_required` | The recorded derivation uses source edits unavailable together in any one donor history. It does not prove uniqueness of the derivation. |

Checks are user-provided programs. Distinct command vectors do not ensure
independent semantics. A certificate is scoped to the given records and
behaviors. A real issue in the [experiments](../bench/README.md) passed
upstream tests and still disagreed with the reference at signed zero.

## The smallest justified next task

Two separate questions matter after a miss.

1. **What can the next worker keep?** Among measured admissible programs,
   choose one passing the most checks. Break ties by the number of edits
   and then mask. Its missing set is minimum in cardinality for the measured
   rows. Confirm the witness by reapplying the exported patch.
2. **What has never worked together?** Each row contributes its set of
   failed checks. A hitting set intersects all those sets. No measured
   program satisfies every check in this core. Removing any member of an
   inclusion-minimal core leaves a subset with a concrete passing witness.
   The card supplies those masks. The smallest core can be different from
   the checks the chosen worker still has to fix.

The solver looks for a single check that no observed version passed.
If one exists, that alone proves a minimum. Otherwise it removes
redundant failure rows. A row that fails every check failed by another
row adds no constraint. Checks that occur in the same remaining failure
rows can be represented by one of them. Substituting a representative
preserves coverage, and choosing two from one group can never improve
a minimum. This grouping only concerns the present evidence. It says
nothing about how the tests will behave on a new program.

The search for this conflict limits the number of retained sets. If it
truncates, it reduces the selected set by deletion. It still certifies
minimum size if the result matches a lower bound. Each pairwise disjoint
failure row needs a different check. With no common failing check, the
minimum is at least two. Otherwise it withholds the minimum flag.

The scope `observed` says only what was measured. `enumerated` requires
complete traversal of the bounded vocabulary and valid evidence for every
admissible mask. The enumerator caps results at 4,096 masks and separately
limits work. A time limit, empty queue or failed command cannot establish
exhaustion.

## Proving a limit without running every combination

Suppose someone tried all three reader versions. Each one failed at
least one of two isolated reader checks. Any choice of writer still
leaves a reader failure. If one observed program fails just one check
in total, we know the smallest number of checks a worker has to fix in
that vocabulary. We might have tested only three of a million programs.
The name of the failing check can differ across programs.

For each group of isolated commands, [the verifier](../mosaic/factors.py)
indexes known failures by the selected edits on those paths. Equal
selections render equal bytes there. Different selections rendering
equal bytes get separate entries, which can only lose evidence. A
skipped result contributes nothing. The argument assumes the same clean
commit, fixed checker inputs and deterministic execution as scoped
reuse. An unscoped integration failure cannot supply this bound.

Start with all relevant edits undecided. Branch on excluding or including
one edit. Including it rules out its conflicts. Every legal program
remains in at least one branch. Ignoring additional path requirements
can leave extra branches. Once all edits for a group are decided, any
failures in that entry apply to **every** completion of the branch.
Accumulate distinct failed checks. Close a branch once their count
reaches the target. If every branch closes, every admissible program
fails at least that many checks. Reaching an uncovered leaf or hitting
the work limit gives no proof. The default limit per claim is 4,096
nodes, reduced to keep table visits at or below 250,000.

The report can carry two independently verified claims in
`scope_certificate` without changing `residual.scope` or `exhaustive`.

* `minimum_missing.count` matches the lower bound to the reproduced
  witness. This proves the minimum count in the edit space.
* `conflict.checks` names a set that no program can satisfy together.
  The same argument uses a target of one restricted to that set.
  If `minimum_cardinality` is true, the observations already rule out
  a smaller conflict. Adding more programs cannot invalidate an
  observed passing witness for any smaller set.

`mosaic audit` rebuilds the claims from the ledger. To check the
algorithm against an independent exhaustive oracle run
`python -B -m bench.verify_scope_proof`. It compares all 80,664 tested
bounds with direct enumeration, then checks 57,120 traces with
overlapping paths, dependencies and partial evidence. It also tests
different edit recipes for the same bytes and synthesized edits.
These finite tests do not verify arbitrary user checkers.

## What would a fix cost?

The [contrast](../mosaic/diagnosis.py) compares a missing behavior with
the checks the witness preserves. Its scope is the admissible programs
measured in this report. For each tree use the latest observation,
including any resolution of skipped checks. A broken observation
cannot supply an alternative.

* **Lower bound.** Give every skipped check a pass. Among programs
  that could gain the missing behavior, count the fewest preserved
  checks that must fail. If none could gain it, both bounds are null.
* **Upper bound.** Give every skipped check a failure. Among programs
  that actually gained the behavior, choose the fewest possible losses
  under this pessimistic assumption. Break ties by fewer unmeasured
  preserved checks, fewer edit differences from the witness and mask.
  If no gain was measured, this bound is null.

Changing a skipped check from failure to pass can only add eligible
programs or lower their loss. These two extremes therefore bound the
minimum in every completion of the table. Equal finite bounds prove
the count and provide an example attaining it. The receipt keeps the
measured losses and skipped checks separate. It never assigns a result
to a skipped check. This statement about the recorded alternatives
places no cost constraint on an unseen repair.

## A small set of examples

The first missing check may have no example, even when another missing
check does. For every missing behavior with an actual pass, collect the
IDs of all programs demonstrating it. A set of programs intersects every
one of those lists exactly when it demonstrates all the available
behaviors collectively. Reuse the conflict solver on this transposed
table. Assign each behavior once to a selected program that passed it.
If the proof ends early, withhold the minimum flag unless a matching
lower bound is available. The [replay](../bench/HANDOFF.md) compares
the results to direct enumeration. An example set has no implication
about whether its edits can be combined.

## Which checks can wait?

`defer` marks individual commands that can be skipped once there is
a measured failure. The base and every possible solution are evaluated
in full. For any other tree let **L** be its measured passes and **U**
be those passes plus the unmeasured checks. For deterministic checks the
true pass set sits between these two bounds. The planner can explore
using **U**, but neither a successful output nor a handoff may rely on a
guessed success.

For an unresolved search the following procedure can certify a result
without filling the entire matrix.

1. Find the tree that would be best if all its missing measurements
   passed. If it has unmeasured checks, request evidence and repeat. When the
   best possible tree has a complete row, it is an actual maximizer.
2. Seek a minimum conflict on the lower table **L**. If no upper
   row **U** could satisfy it, it is already proved. Its deletion
   witnesses come from **L**. A truncated search can still report
   inclusion minimality without claiming a minimum size.
3. If an upper row could satisfy that conflict and the lower minimum is
   proved, try a conflict on the upper table. Any such conflict is valid
   for the real measurements. If its size equals the lower minimum,
   **choose this conflict instead**. Every smaller set fits some lower
   row, so in particular every one-check deletion has a concrete witness.
   The upper search need not prove its own optimality. If the bounds do
   not meet, resolve a possible counterexample to the lower conflict
   and repeat from step 1.

For example, consider checks A, B and C. The base passes only C. A later
program failed B and C, with A still unmeasured. The base is at least as
good as the other program even if A passes, and wins the tie. Trying to
prove that A always fails would require another execution. B already
failed on both programs. Naming B proves a minimum conflict immediately.
The next worker still needs to fix **both** A and B on the base and keep
C passing. See [the replay](../bench/CERTIFICATES.md) for the size of the
effect and where it vanished. Reports marked `bounds-v2` resolve a
chosen row in full. Audit retains that behavior for those records.

Reports marked `selective-v3` can request just one command. When the
nearest program could change, try the unmeasured check with the highest
observed failure rate, adding one failure and one success to each count.
Ties use contract order. When challenging a conflict, choose among its
missing checks. If a program would still be nearest after failing all
its remaining checks, the witness will need every one of them. Finish
it in one step. See [the comparison](../bench/CELLS.md) for the
counterexamples to ranking checks by failure frequency.

Each repeat measures at least one new check or discards a tree after an
indeterminate result. A discarded tree cannot support an exhaustion
claim. Each new observation links to the earlier evidence it extends. Each command runs in a fresh copy. Independent acceptance always
checks its full contract.

Consider a two-check problem. Tree A passed one and failed two. Tree B
failed one and has not yet run two. Either way neither tree can solve
the problem. Completing B distinguishes a never-passed check from two
individually feasible checks that are incompatible. A simple early exit
cannot distinguish those explanations.

See the [fixed-table evaluation](../bench/DEFER.md) for comparisons with
eager and fail-fast execution. A change in search order can change the
set of measured trees. The bounds apply to the actual rows in a run.

## Adaptation and trust

Under `--reuse`, a new donor may move all the old bit positions. For an
eligible prior miss, map each selected edit into the new vocabulary by
its full interval and replacement. Discard unavailable, conflicting or
byte-different combinations. Surviving rows are placed into the evidence
table immediately, even when the new planner would never have asked
the old question. They remain linked to their original measurements.
A previously failed proposal never becomes an original donor or a fresh
query by this procedure.

Local measurements are tied to a task and execution fingerprint. Opposing
verdicts for the same tree and fingerprint invalidate the observation.
The ledger keeps both records. Offline audit reconstructs the edit
coordinates, conflict and dependency maps, verdicts and exported bytes.
It distinguishes JSON numbers from booleans and rejects duplicate keys.
Each confirmation needs a separate, later ledger measurement. The
auditor totals new test processes and their recorded durations, including
coverage runs. This checks consistency with the local records. External
billing and the accuracy of the underlying clock remain unverified.

A soft deadline
uses a monotonic clock. Once expired, every later query also sees it
expired. Recording the first check that stops work (`deadline_poll`,
numbered from one, or `null` if none) suffices to replay scheduling
without recreating the original clock. The replay checks the trace and
diagnosis under that boundary. Older timed searches lack the boundary,
so the auditor recomputes their residual claims from the recorded
measurements and checks enumeration separately when claimed. A
superseded handoff remains auditable but cannot launch a new worker.

Training votes come from executed nominations and independently checked
answers. The default ordering breaks ties. A separate scheduler estimates
the value of another agent on tasks where earlier choices failed,
charging work even when it fails. Training on a biased task or agent sample
can mislead both mechanisms. The [agent guide](agents.md) describes how
to inspect, apply and replace these policies. The [research notes](research.md)
identify prior work and outstanding questions.

## Extending a contract

Adding more conjuncts cannot turn a measured failure into a pass. The
extension command uses that implication only for an unchanged base,
environment and inherited check definitions. It copies no positive
conclusion. A recorded failure on the old contract becomes a partial
observation in the new state, with known checks mapped by name and missing
ones left unknown. Copying bit positions would be wrong when inserting
a name changes the order of the checks. The same witness and conflict
bounds apply to these observations. A fresh base and fresh final
confirmations still check the whole contract.

The branch contains the sealed prior report. An inherited observation
points to its exact trace position and report digest. The verifier
rebuilds the enlarged contract, checks source identity and recomputes the
verdict from named checks. Raw test output stays in the parent ledger.
Tests must be deterministic under the declared dependencies. A separate
acceptance decision requires another independent set of commands.

## Asking for the next coverage profile

An optional [transfer step](../mosaic/influence.py) takes the 32 highest
scoring original versions with complete measurements, including the
base if eligible. For a pair of versions, group nearby changes on their
shared base. Translate each group to a line interval in each version.
A group can move from R to L only if a check passed uniquely by R
reached it and no check passed uniquely by L reached it. Either
version's observed hits count. Transfer groups supported by identical
checks together and consider the union as well. Rerun the actual result.

Let `S` denote the supporting checks, `D` the edit bits toggled and
`M = L XOR D`. Lower ranks win, using the following tuple, followed by
the original pair order for attribution ties.

```text
(-|P(L) union S|, |P(R) minus (P(L) union S)|, |D|, M, L)
```

The first coordinate can never beat the negative size of the union
of both parents' pass sets. The second can never beat zero. For the
remaining coordinates, consider any single region whose toggle gives
an unmeasured mask. A multiple-region proposal toggles at least the
two smallest eligible groups' combined size because the groups are
disjoint. Give that possibility the smallest mask, zero. A transfer of
all differing regions merely reproduces the other parent.

With one profile in hand, reject a direction for a region if it already
has a contrary hit. When the opposite interval is empty, also require
an observed favorable hit. Every rejected direction stays impossible
under any completion of the second profile. Compare the most optimistic
remaining rank with the best realized proposal, evaluating unresolved
pairs only when they could still precede the proposal. Preserve the
original tie order. Pop the earliest occurrence of each mask and apply
the usual syntax check. See [the comparison](../bench/LAZY.md).

This proves an ordering property for this particular generator under
stable measurements. Coverage remains a heuristic for whether an edit
will work. The planner may learn that the transfer rule has nothing
to propose without ruling out other ways of solving the task.

## Learning from parallel assignments

A test can stay red on every input. A different test that just turned
green can still demonstrate the missing behavior inside the same
implementation. With `--coverage`, Mosaic also looks at pairs of edited
Python assignments with identical target syntax in the same file and
enclosing class. Both right-hand sides must come entirely from observed
edit spans. Only names, attribute paths, `True`, `False` and `None` are
eligible. No call or string literal is copied by this rule.

The search considers the most successful fully observed donor. Ties
favor the most gains over the base and then the earlier submission.
A newly passing check must execute the source assignment without a
failing hit there. A check still uncovered by the base and all fully
observed inputs must execute the destination without a passing hit
there. The rule copies the source expression over the destination,
keeping all other edits in place. A name shared by two methods may
refer to different objects. Every proposal needs normal testing.

The [implementation](../mosaic/analogy.py) considers at most 32 matching
writes per target in an input and retains up to 64 new edit alternatives,
favoring nearby writes. These alternatives also enter the ordinary finite
search when coverage is enabled. They can change which combinations
fit within a search budget. The report links each new edit to both
original edits, its parent and its two line numbers. Older reports
retain their own search space during offline audit. See the
[Django comparison](../bench/ANALOGY.md) for a useful example and the
limits of the evidence.

## Using shared edit locations without copying a proposed fix

Several attempts can be wrong about **what** to do at the same site.
When `--coverage` is enabled, [this rule](../mosaic/branches.py)
looks for Python conditionals touched by at least two distinct original
versions. Both branches must contain assignments to simple names, with
at least one shared target. Nested conditionals are allowed. The site
must be inside a function with no explicit global or nonlocal declarations.
The whole site can contain at most 8,192 characters.

Try keeping one branch and removing its guard and the other branch.
Keep the original lines and adjust indentation. Reparse and compare the
result against the syntax tree produced by splicing in the chosen body.
This rejects a rewrite that changes an embedded multiline string.
It cannot detect semantic side effects from a removed condition or
expression. Broader support, fewer subscripts and then keeping the
default branch determine priority. Inspect at most four alternatives.

To prioritize a `simplify` proposal, two fully evaluated versions that
touched the site must each improve at least one base check. A test that
passes on neither the base nor any fully observed input must visit the
site on the base. One base profile suffices. Just as for assignment
transfers, the static alternatives are also available to the ordinary
finite search. A fallback proposal may lack this profile evidence.
All proposals are subject to the ordinary contract and dependency checks.

`branches` lists the source range and supporting version masks. Masks
refer to edit sets in this report. A repeated snapshot adds no vote.
The branch text came from the base, so a standalone simplification has
empty `donors` and `cross_run_required` is false. The auditor reconstructs
the supported locations, exact donor sets and whether one run's history
contains all contributing edits. See [the Django case](../bench/CHALLENGES.md)
for an example where simpler alternatives also worked on the initial tests.

## One equality, many positions

Suppose a test expects a row of twelve values and two attempts each
change six expressions. Each attempt corrects some fields and breaks
others. All programs fail. Even their line coverage can be identical.

1. Compare each outer position with its expected value. Mark positions
   that change from wrong to right, or right to wrong, relative to the
   anchor. Use only the same failing check, source location and outer
   schema on programs with the same complete verdicts.
2. For each edit, list the programs in which it differs from the anchor.
   Edits with identical lists are indistinguishable so far. For each
   position, find the programs where its agreement changed. A matching
   list identifies the edits that could have had that effect alone.
3. Keep groups with gains alone. Leave out groups with losses alone.
   Divide every mixed group in half and change one half of **each**
   in the same program. Test it, then build the lists again. A group
   containing only losses can become useful if a later test contradicts
   this assumption. No combination is excluded from ordinary search.
4. If no group explains a changed position or no useful split remains,
   try a [paired distance comparison](#distances-on-failing-checks).
   It ranks one-edit changes on matching observations. A completely
   different error or a later assertion can end the experiment.

**Conditional bound.** Consider compatible binary choices where each
appears changed in some observation. Suppose each position's agreement
is constant or depends on a single choice, a satisfying assignment
exists, every subset can be run, and matching all positions passes the
suite. A mixed group must contain at least two choices. Splitting all
mixed groups at once halves the largest such group, rounding up. If its
initial size is `m`, at most `ceil(log2(m))` experiments separate all
required opposing choices. One final assembly suffices. With six edits
always observed together this gives three splits plus one assembly.
The planner caps this phase at eight proposals within the search budget.
See the [exhaustive small tests](../tests/test_comparisons.py) and
[transfer design](../bench/RECORDS.md).

These conditions can fail in ordinary programs. Two jointly necessary
changes can look inert. An assertion inside a loop can execute on a
different example at the same line. A field can improve while another
test fails. Every proposal runs in the ordinary checker. Position counts
can break ties between identical verdicts. They never add tests to a
certificate or prove that one remaining position is the minimum possible.

### The next position to fix

For each comparable observation, form the set of positions that differ.
Find a small set of positions that intersects **every** such set.
No observed program in this table matched all of them together.
A position that always differed is enough. Otherwise the search can
discover a conflict among several positions. If more than 24 positions
or 64 comparable rows would require a combinatorial search, skip that
search. The common-position test still works on wider rows.

The task lists this conflict, whether its minimum size was proved,
and the subset that the starting program still gets wrong. Fixing
the subset while preserving all current matches would exceed the
observed table on this conflict. A fresh worker may add edits outside
the table. A test passing at the original site and failing somewhere
else can hide the comparison. Mosaic marks a changed site unavailable.

[Check a change](usage.md#test-the-next-small-change) against a freshly
reproduced witness. A matching position in a record can reveal useful
progress without turning a failed test into a successful one.

## Distances on failing checks

An optional batch probe can give a distance from 0 to 10,000 alongside
each Boolean answer. Lower is closer. A passing check contributes zero
distance. A zero on a failing check still means failure. Mosaic ignores
malformed or incomplete hint vectors, preserves the actual verdicts,
and never uses a distance to certify a solution or a minimum. Individual
commands supply only zero for success or 10,000 for failure.

When the task enables distances, adaptive search uses fully measured
programs with valid hints. It compares pairs that differ by exactly one
edit, limiting each measured gain by what that check still needs at the
chosen program. Every observed regression counts in full. A correction
can help on one input but damage another. The [comparison](../bench/DISTANCE.md)
gives the precise ranking. The routine examines up to 64 programs as
the starting sides of pairs, and up to 16 anchors. Above 128 edits or
512 checks, or without paired evidence, ordinary search takes over.
Prior memory, file replacements, propagation and coverage can still run
first. All proposals use the same budget. Hints are local to a measured
execution. A skipped check cannot teach this rule.

## Learning from a failing call sequence

[The call planner](../mosaic/call_plan.py) tries one condition on a
pure function's arguments. Its two sides run two different versions of
the body, drawn from the failed search. Conditions come from a
[fixed vocabulary](../mosaic/call_facts.py). A condition assigns every
observed call to one side. Keep the cheapest representative when two
conditions induce the same partition up to reversal. A later trial may
reach new calls and distinguish formerly equivalent conditions, so
recompute the partitions after each failure.

### One test can rule out many branches

Assume independent deterministic tests, pure functions and value
semantics. Consider the calls reached by a particular failed test
before it stopped. If a candidate would give the same response on every
one of these calls, that test will fail again. Induct on calls. Until
the first changed response the test has the same state, so it makes
the same next call or ends with the same failure. A different response
is necessary. It need not be sufficient.

For a proposed split, gather the providers that would replay **all**
observed responses on the true side of that trace. Do the same on the
false side. No calls on a side permit every provider there. Every
pair in the Cartesian product repeats the failure and can be removed
from the queue. The union of these forbidden pairs over tests and
trials leaves the remaining candidates. For one call per test the
operation reduces to intersecting the passing providers on each side.
When several calls occur, the first observed response change can
also lead to an entirely new sequence. Record the trial and repeat.

The [probe](../mosaic/call_probe.py) observes calls only inside tests.
It assumes replay by identity when the same body would run. For small
built-in scalar arguments and non-None scalar returns, a second body
can also supply the response if the two executions agree on the test,
call number, arguments and return. Per-invocation salted hashes travel
from the profiling subprocess. The local receipt retains integer
equivalence classes. Zero means no comparison. The probe skips
agreement on exceptions, containers and arbitrary objects. Calling a
different version is still allowed on those inputs.

Prefer a simple predicate, fewer whole-test failures, shorter versions
and stable order. The CLI uses no exception-count tie break. The
[one-call archive](../bench/SWITCH.md) could count individual exceptions
and included this tie break. A failure can block a choice only under
the model above. Tracing does not establish purity or independence.
Compiled patches must pass uninstrumented tests in two fresh processes.

### Limit the next worker's scope

For each fallback version, consider either side of every supported
split and the whole function. Count the tests whose observed calls
visit the proposed replacement region, even if the fallback passed.
Discard choices that miss any failure of this fallback. Choose the
fewest affected tests. Break ties by the number of calls in the
region, then simplicity and stable program order.

Until the first call into that region, a replacement cannot affect the
trace under the stated assumptions. This gives a scoped minimum over
observed tests and admissible branches. It does not minimize source
length, calls after that first change or behavior on untested inputs.
The [executable handoff](usage.md#choose-a-version-at-each-call) checks
that the task, fallback and conditions still match, then runs the
entire contract. A new implementation can fail as a standalone program
while contributing the missing behavior on its branch.

### What the audit checks

For compatible versions [source assembly](../mosaic/call_source.py)
shares common statements and sometimes reduces the difference to one
conditional expression. It captures the condition before any shared
prefix that might modify a parameter. A shared rendering has to parse
back into the two original syntax trees after specializing its choice.
If the forms cannot be shared or a local binding might shadow a global,
the two bodies can remain separate.

[Replay](../mosaic/call_repair.py) checks the parent search, compatible
sources, observation shapes, branch decisions, patch bytes and recorded
test verdicts. It does not rerun a test, authenticate the host or
rederive measured argument properties from saved values. The values
are deliberately absent. A changed verdict, unsupported test runner or
failed trace stops the live operation.
