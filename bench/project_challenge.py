"""Compare new observations against the base, a CLI answer and a historical control."""

from __future__ import annotations

import argparse
import time
from pathlib import Path

from mosaic.ledger import Ledger

from .evidence import read, require, sha
from .fresh_cli import CASES
from .fresh_gate import checkout, upstream
from .fresh_pool import HERE, configure, load
from .fresh_search import run, run_candidate
from .native import apply_bytes
from .sources import prepare
from .study import atomic

SCRIPT = HERE / "fixtures/django_observe.py"


def compare(case, source, root):
    prepare(configure(), case)
    _, base, _ = load(case)
    claim = read(source / case / "decision.json")
    require(claim["new"], "no answer")
    with Ledger(source / case / "state") as log:
        require(sha(log.report(log.latest())) == claim["report"], "report drift")
        solution = log.tree(claim["tree"])
    folder = root / case
    folder.mkdir(parents=True, exist_ok=True)
    pin = {"driver": sha(SCRIPT.read_bytes()), "claim": sha(claim), "source": sha(base)}
    identity = folder / "pin.json"
    if not identity.exists():
        atomic(identity, pin)
    require(read(identity) == pin, "different experiment")
    for name in ("base", "answer", "reference", "reference-repeat", "answer-repeat"):
        path = folder / (name + ".json")
        if not path.exists():
            start = time.monotonic()
            with checkout(case) as repo:
                if name.startswith("reference"):
                    apply_bytes(repo, upstream(case))
                    tree = {p: (repo / p).read_bytes().decode() for p in base}
                    for p, value in base.items():
                        (repo / p).write_bytes(value.encode())
                else:
                    tree = solution if name.startswith("answer") else base
                setup = time.monotonic() - start
                record = run_candidate(repo, base, tree, lambda: run(case, repo, SCRIPT))
                record.update(setup=setup, elapsed=time.monotonic() - start - setup)
                atomic(path, record)
        item = read(path)
        require("error" not in item, "unavailable observation")
        print(case, name, item["tree"][:8], round(item["seconds"], 2), flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cli", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    for case in CASES:
        compare(case, args.cli.resolve(), args.out.resolve())


if __name__ == "__main__":
    main()
