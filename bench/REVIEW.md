# Can a passing repair hide a different defect?

[Six earlier upstream defects](results/challenge/transfer/README.md)
supply this controlled integration test. Each pair contains an old
implementation, a historical fix, earlier tests that pass on both,
and a regression that distinguishes them. The data and results were
already known. This exercise checks a workflow, with no blind transfer
claim.

Form six local Git projects with three different modules each. Hide
one regression at a time. Use only the earlier tests for the hidden
module. Use the regression tests of one module from each other project.
For the visible modules choose the east edge, zero factor and duplicate
range examples, where an incorrect value fails an assertion. Uncaught
errors can interrupt normal pytest discovery. Keep all six hidden targets,
including the problems whose own regression exercises an exception.

Start each project with all three old implementations. Provide three
patches, each carrying exactly one upstream fix. A single submitted
patch cannot satisfy both visible regressions. Run
`mosaic rescue --runner pytest --budget 1`. Keep unsupported tasks and
misses in the denominator.

Compare the ordinary `challenge --pytest tests` with `--explore 1`
and the same test tracing, and with `--explore 1` without tracing.
Use the default limit of 128 inputs. No arm gets a function name.
All three methods make their choices before the separate historical
scorer sees the proposed behaviors. Count success only for the intended
entry point and defect family. For the traced exploration, simulate
the reviewer's answer with the known upstream fix after scoring.
Check that the emitted patch reproduces the expected program and
passes the strengthened suite twice. Run the later regression twice
on each first solution and on the simple union of all three files.

The modules come from real libraries. Grouping three problems in a
repository and giving a worker each upstream fix are experimental
choices. A direct union has every upstream fix by construction. The
question is whether the harness can expose the missing behavior,
ask for an answer and retain a checked patch. No participant in
this study is a live coding agent.
