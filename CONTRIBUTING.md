# Contributing to Mosaic

Start with a failure someone else can reproduce in a disposable Git
repository. State the base revision, editable paths, expected behavior,
observations and what would convince you the problem is fixed. Replace
private inputs with a small permitted fixture. Keep raw agent traces,
source bundles, credentials and local state out of issues and pull requests.

## Local checks

Use Python 3.11+ and Git. From the checkout run

```sh
python3 -B -m unittest discover -s tests -v
python3 examples/quickstart.py
python3 examples/lineage.py
```

To exercise the distribution in an isolated virtual environment, run

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
python examples/quickstart.py --installed
python examples/lineage.py --installed
```

Ruff is optional for local formatting. Run `ruff check mosaic tests bench examples`
and `ruff format --check mosaic tests bench examples` when available.

## A change to search or learning

Add the smallest counterexample that discriminates between the current
behavior and your proposal. Include the rejected candidates in a comparison.
Give baselines the same attempts and initial evidence. Keep selection,
new solutions and unverified guesses separate. Pin the data, code and
budget before measuring transfer, and preserve earlier negative results.
Record which costs are known. See the [evaluation contract](bench/PROTOCOL.md).

Keep the core usable offline. A search strategy can propose bytes and
explain its choice. It must never call a model, modify the caller's checkout,
relax a check or train on its own unverified answer. Exercise interruption,
failure and stale state when changing how Mosaic launches a command.

Only run third-party examples you have reviewed in a suitable environment.
The [execution boundaries](SECURITY.md) apply to every benchmark as well.
