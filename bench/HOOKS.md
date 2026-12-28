# Transplanting a change that never runs

## An exposed failure

On [Django 11292](ALIGNMENT.md#upstream-verdicts), two workers independently
replaced the empty body of a customization hook with a call registering
a new argument. Both passed all eight public checks. Both failed on
a real command that overrides the hook. Every one of 14 search policies
chose the same false positive. The earlier experiment stands as measured.

We saw the historical regression and reference changes. This follow-up
tests whether the earlier failure can yield a general, executable rule.
It cannot be a fresh test of correctness or superiority.

## Procedure

Use the [public checks](fixtures/alignment.py) unchanged. In a new Git
repository corresponding to the pinned base, import the two applicable
submissions through the actual CLI. Require the same nomination.
Introduce one [additional check](fixtures/overriding.py) where the command
registers a custom format. Use `certify --refine-to` to make a new task
only if that check rejects both publicly successful programs. The
additional check is exposed from this point on.

Give the default search and version 5 of `--propagate` one additional
program each on the strengthened task. Retain any first passing program,
including a previous hit. Compare the new implementation on an independent
copy of the same child state to avoid benefiting from its rivals' search
history. Charge wall time, CPU and executions for every stage and every
unsuccessful trial. Keep the original model expense unknown.

Test a structural rule. If different versions replace an empty hook with
a similar operation but all miss a check, try placing the operation
before dispatch to that hook. Require a direct receiver, a matching
argument, another call of the same form in the caller and a shared literal
first argument across attempts. Prefer a conditional variant using
a declared instance attribute. Keep the original empty hook and require
a fresh execution. A caller may interact with application overrides in
unanticipated ways. Repeating a registration can create a conflict.

Also try moving each donor independently. Compare with the simplest
possible rule that moves the first donor without using evidence from the
other. Repeat a successful candidate against the three historical methods
and compare with the upstream implementation on the separately designed
[additional scenarios](fixtures/independent.py). Report discrepancies,
including regressions against the base that also affect the historical
implementation. Check all 30 submissions for byte and syntax matches on
the declared file. Candidate generation may use only the base, failed
attempts and exposed Boolean measurements. Withhold extra scenarios
from the search. No inference during recovery.

The additional driver was written by an agent with the original tasks
and unmodified source, isolated from the patch and results. Its original
SHA-256 is `e020d38241ceff58eaa7fb986c700b39de5c69c2caa824df6857c3eb31bad3dd`.
The author ran both base cases. We inspected the scenarios before
implementation. This is a separate test author, without a blind external
replication.
