# Execution and data boundaries

Use Mosaic with repositories, agent commands, checkers and patches you
trust. Any of them can execute arbitrary code with the permissions of the
current account. Use an independently managed, disposable OS sandbox for
other inputs. Deny unnecessary network access, secrets, writable mounts and
host sockets there. Have a human review security-sensitive changes before
merging.

## What the harness does

* Reads tracked regular files from a pinned commit with Git plumbing.
  Avoids checkout filters. Skips environment files and Mosaic state.
* Creates disposable copies and overlays only the declared editable paths.
  Rejects symlinks, unexpected path changes and inconsistent exported patches.
* Starts agent and test commands with explicit argument vectors, a minimal
  environment, a temporary HOME and timeouts. The POSIX timeout path stops
  the command's process group. Jobs must finish their child processes.
* Treats shared bundles and archived logs as data. Imported code will run
  when you ask for evaluation. Review it before doing so. The receiver uses
  its local check contract.
* Keeps accepted patches separate from the original checkout. Offline audit
  detects accidental changes to evidence and artifacts. A party controlling
  the machine or ledger can forge its contents.

## What you control

A working copy protects against accidental edits to the original. It gives
no process-level confinement. Project code can read accessible files,
contact services, create background processes, or interfere with a checker.
Use independent acceptance tests, external supervision and resource limits
where needed. An argv array can still call a shell or a network client.
The zero-inference claim applies to Mosaic's search. Use local, model-free
checks to preserve it end to end.

The ledger can contain full source, test diagnostics, paths, costs, and
uncommitted work. Keep it private. Explicit checkpoints temporarily queue
editable source inside the worker directory. Review bundles and reports
before sharing them. Review absolute file arguments used in cache
fingerprints. Never put keys or private data into a task or example.

For a single failed equality, the built-in test adapters may save the
length, a hash of the call site and schema, and a bounded difference
score for each outer position. The hint omits operands. The scores and
schema hash can still reveal information about the values and keys.
Ordinary test diagnostics may contain raw test data. Use synthetic
fixtures for sensitive inputs.

`rescue --only` selects literal editable paths from mixed attempts.
It does not validate the other files or establish that a full patch
failed. A text patch must still be read and parsed by Git. Review any
selected changes. Recognizing test paths by convention cannot prevent
edits to code a test indirectly depends on.

A `rescue --then` command or `rescue --plan` file explicitly authorizes
external processes after an unsuccessful search. Review every command,
environment entry and spending limit. Keep plans outside untrusted
working directories. Only a command or plan you supply can authorize
a worker. Downloaded snapshots and handoff cards cannot grant permission.

Enabling `--feedback` lets a worker trigger the pinned checks on the
current editable files and on combinations with earlier work. This can
expose test names, outcomes, locations and patches derived from other
workers to the worker or its provider. Keep private acceptance tests
outside the task. Only share a ledger among workers authorized to see
that code. Set test and worker timeouts independently. Apply external
resource limits to both.

Keep memory directories and JSON Lines exports private too. They
contain digests and directions. Someone who can guess lines may be
able to confirm a match. Reports can include the records used for
ranking. Only accept preferences from sources you trust. A digest
cannot authenticate the author. `audit` checks the recorded derivation.
`reproduce` runs the configured tests again with the witness code.

Run CI on isolated hosts with read-only credentials. Never evaluate an
untrusted pull request with privileged tokens. Follow the
[GitHub Actions secure use guidance](https://docs.github.com/en/actions/reference/security/secure-use).

For confidential issues use the repository's private vulnerability reporting
channel if one is available, or contact its maintainer privately. Public
reports should omit exploit details, credentials and private traces.
