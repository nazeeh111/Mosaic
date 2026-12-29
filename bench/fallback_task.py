"""Export the smallest observed missing behavior as an ordinary, replayable Mosaic task."""

import argparse
import json
from pathlib import Path

from mosaic.audit import audit
from mosaic.control import reproduce
from mosaic.engine import recover
from mosaic.ledger import Ledger
from mosaic.workspace import git

from .evidence import require
from .fallback_pool import CASE, load
from .fallback_trial import CHECK, DATA, NAMES, elapsed, python, tick
from .sources import unpack
from .study import atomic


def prepare(dest):
    root = dest / "source"
    root.mkdir(parents=True)
    base, inputs, records = load()
    unpack(CASE, root, include_tests=False)
    git(root, "init", "-q", "-b", "main")
    git(root, "add", "--force", "--", "django")
    git(
        root,
        "-c",
        "user.name=Mosaic",
        "-c",
        "user.email=local@localhost",
        "commit",
        "-qm",
        "Public label fixture",
    )
    task = {
        "version": 1,
        "goal": "Respect rendered IDs for option labels. Preserve custom, grouped and default IDs. Leave the label ID absent when automatic IDs are disabled.",
        "paths": sorted(base),
        "probe": {
            "names": NAMES,
            "argv": [python(CASE), "-I", "-B", str(CHECK), ".", str(DATA / "deps"), "mosaic"],
        },
        "timeout": 360,
    }
    atomic(dest / "task.json", task)
    with Ledger(dest / "state", root, task) as ledger:
        require(ledger.ws.base == base, "checkout changed")
        for run, info in records.items():
            if "tree" in info:
                ledger.record(run, "terminal", inputs[info["tree"]])


def replay(dest):
    with Ledger(dest / "state") as ledger:
        report, folder = recover(ledger, budget=0, reuse=True)
        require(audit(ledger, folder / "report.json")["consistent"], "failed audit")
        check = reproduce(ledger, folder / "next.json")
        require(
            check["status"] == "reproduced"
            and check["checks"] == {k: k != "disabled" for k in NAMES},
            "witness",
        )
        return {"directory": str(folder), "evidence": check["evidence"], "cost": report["cost"]}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("work", type=Path)
    dest = p.parse_args().work.resolve()
    start = tick()
    prepare(dest)
    result = replay(dest)
    result["time"] = elapsed(start)
    atomic(dest / "replayed.json", result)
    print(json.dumps(result))
