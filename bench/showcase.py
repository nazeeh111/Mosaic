"""Run the production harness on the unmodified Django 14315 donor pool."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from mosaic.engine import recover
from mosaic.ledger import Ledger
from mosaic.workspace import digest, git

from .native import apply_bytes, checkout, read, run
from .probes import NAMES
from .sources import CASES, DATA, LOCK, build_pool, candidates, prepare


def main():
    case = "14315"
    lock = json.loads(LOCK.read_text())
    prepare(lock, case)
    pool = candidates(lock, [case])[case]
    with checkout(case, tests=False) as root:
        base, inputs = build_pool(case, root, pool)
    if len(inputs) != 14:
        raise ValueError("incomplete public failure pool")
    out = Path(tempfile.mkdtemp(prefix="showcase-", dir=DATA)).resolve()
    repo = out / "input"
    for name, text in base.items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode())
    # Ensure Python imports the pinned files even if Django is installed.
    (repo / "django/__init__.py").write_bytes(b"")
    git(repo, "init", "-q", "-b", "main")
    git(repo, "add", "django")
    git(
        repo,
        "-c",
        "user.name=Local",
        "-c",
        "user.email=local@localhost",
        "commit",
        "-qm",
        lock["tasks"][case]["base"],
    )
    spec = {
        "version": 1,
        "goal": "Preserve dbshell inheritance and PostgreSQL overrides.",
        "paths": CASES[case],
        "timeout": 120,
        "probe": {
            "names": NAMES[case],
            "argv": [
                "{python}",
                "-I",
                "-B",
                str(Path(__file__).with_name("django_probe.py").resolve()),
            ],
        },
    }
    print("Working directory", out, flush=True)
    with Ledger(out / ".mosaic", repo, spec) as store:
        for name, tree in inputs.items():
            store.record(name, "terminal", tree)
        result, directory = recover(store, budget=32)
        print("Search", result["status"], result["first_hit"], result["attempts"], flush=True)
        if not result.get("new_over_failed_pool"):
            raise ValueError("recovery not established")
        payload = (directory / "solution.patch").read_bytes()
        if not result["single_deletion_minimal"]:
            raise ValueError("reduction did not finish")
    checks = []
    for _ in range(2):
        with checkout(case, tests=True) as full:
            if read(full, case) != base:
                raise ValueError("base drift")
            apply_bytes(full, payload)
            if digest(read(full, case)) != result["tree"]:
                raise ValueError("wrong applied tree")
            replay = run(case, full, "oracle")
            if not replay.get("passed") or replay["executed"] != 11:
                raise ValueError(replay)
            checks.append(replay)
    (out / "audit.json").write_text(
        json.dumps(
            {
                "task": lock["tasks"][case],
                "pool": pool,
                "report": digest(result),
                "patch": digest(payload),
                "gate": checks,
            },
            indent=2,
        )
        + "\n"
    )
    print("Verified", directory / "solution.patch")


if __name__ == "__main__":
    main()
