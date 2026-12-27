# Rebuild a repair without the search engine

[verify_recovery.py](verify_recovery.py) needs Python, Git and pinned
public files. It imports no Mosaic code. This is an independent implementation
of the reconstruction and a way to rerun the tests. The same project produced
it and the original search. External replication is welcome.

## Check the bytes

From the repository root, prepare the inputs and run the isolated verifier.

```sh
python3 -B -m bench.sources 14315 19783 14631
python3 -I -B bench/verify_recovery.py --out work/rebuilt
```

The first step downloads the upstream base archives, PR changes and 17
public prediction and outcome files. Check file identities in
[sources.json](sources.json). The second reads local files and runs Git.
Neither command executes a submission. Omit `--out` to check the bytes
without exporting patches. The destination must be new. A partial run
may leave successfully reconstructed patches in that directory.

The [recipes](recipes.json) contain byte offsets and public archive names.
Each instruction copies a half-open `span` from a donor's patched file into
the original file at `into`. A nested `undo` replaces a unique embedded
span with bytes from the base. The verifier independently applies original
patches, checks every eligible input tree against the published records,
assembles the proposed tree, generates a unified diff and reapplies it
with Git. The full editable tree and exact patch must match the published
hashes. The program checks the declared eligible pools. It does not try
to rediscover rejected or out-of-scope submissions.

| Issue | Inputs in the recorded gate | Reconstruction |
| --- | ---: | --- |
| Django 14315 | 12 distinct trees from 14 submissions | Three sources spanning two client modules |
| SymPy 19783 | 10 distinct trees from 11 submissions | Two changes to quantum operators |
| Django 14631 | 14 submissions and an earlier Mosaic repair | Two sources spanning form validation and bound fields |

The first two are development issues. The last is an exploratory correction
after a failed prospective study. Its earlier patch is included so its
failure can be reproduced. These recipes show how to recover the exact
bytes of the published solutions. They are never provided to the planner.

## Execute a fresh verification

Use a disposable environment with reviewed inputs and no credentials.
See the [execution boundary](../SECURITY.md). The following commands
require Python 3.11 for the pinned checkouts.

```sh
python3 -B -m bench.deps
python3.11 -I -B bench/verify_recovery.py --execute
```

Pass an issue number such as `14315` to check a single case. The verifier
uses the existing independent oracle scripts and the upstream fixtures.
It demands a failing base, passing upstream solution, rejection of all
distinct recorded inputs and two fresh confirmations after Git application.
It checks 396 or 266 observations against the upstream implementations
for the first two cases. For the forms case it runs 18 validation examples,
the 120-test forms module and four comparisons involving file defaults.

The JSON results show what happens when one donor's operations are omitted
and all other chosen edits stay fixed. Omitting the donor of a nested
undo restores the unmodified host operation. This intervention tests
one specific derivation. A different derivation may also exist. An empty
or broken command, unexpected source identity or disagreement on the
solution stops the run. A successful check only covers its stated domain.

## Local verification record

The [retained verdicts](results/reconstruction.jsonl) come from running
the standalone checker with the recipes in `14e5014` on the original
archives. The search engine did not run during this experiment. All 37
input trees failed their respective gates. The three proposals each
passed twice and matched their respective reference observations.
All seven donor withdrawals failed. The Django forms comparisons also
required the complete 120-test module to pass in both confirmations.

| Case | Distinct inputs rejected | Withdrawals rejected | Reference observations per confirmation |
| --- | ---: | ---: | ---: |
| Django 14315 | 12 | 3 | 396 |
| SymPy 19783 | 10 | 2 | 266 |
| Django 14631 | 15 | 2 | 4 |

The JSONL records contain observed preparation and execution wall times
under concurrent local load. They exclude the original agents, the
search and the downloads. No inference was performed. A Boolean false
in `inputs` or `withdrawals` means that version did not pass the gate.
