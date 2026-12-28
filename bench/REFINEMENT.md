# Which regression checks must the next worker see?

## Development protocol

All ten methods in the [five-issue comparison](REBASE.md) selected the
same public pass on Django 14155. Seven original programs passed the
public checks. Each missed two representation methods in the Django
suite. Two other programs broke the public probe. A missing attribute
and a missing indexing operation are visible in the private diagnostic
logs. Missing observations cannot supply pass or fail bits.

A [study of repair traces](https://www.cs.columbia.edu/~junfeng/papers/apr-agents/)
reports weaknesses in regression selection. [Mutation-guided suite
augmentation](https://arxiv.org/abs/2604.01518) tests whether additional
checks change apparent outcomes. The point here is narrower. After an
observed rejection, can an executable subset of an existing gate keep
all measured false positives from returning? This is a hitting-set
problem, a known method for reducing test suites.

Use the parent at `7fccdb8` and its complete 21-program input list.
Keep every observation, including probe errors. Two ordinary
[commands](fixtures/display.py) check whether a wrapped callable keeps its
bindings in the diagnostic string and whether string fields are quoted.
Both derive from failures we already inspected. Both must reject the
unchanged checkout and accept the upstream fix.

Run [the CLI](contract_study.py) with `certify --refine-to`, requiring
two confirmations of the nomination. A complete rejection should produce
a separate task with the smallest justified set of new commands blocking
every graded public pass that failed this gate. Check cardinality directly
against both single-command alternatives. The solver may only call this
a minimum if the result is proven for this finite table. Do not score
this rejection as a repair.

Run the new task first with historical negative evidence and then without
it, zero new proposals both times. Retain all costs, unsuccessful attempts
and inconsistencies. A smaller contract can admit new errors. A program
that survives it must still face the full regression suite. Keep the
original Django methods and a separate [seven-case challenge](fixtures/resolver.py)
as additional checks. A separate agent designed the challenge with
the issue and original file, then ran the unchanged code before seeing
any submitted or repaired implementation. These are exposed development
cases. No fresh generalization or independent laboratory result follows.
