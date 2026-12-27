"""Labelled diagnostic. A rejection motivates new public checks and another search."""

from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path

from mosaic.audit import audit
from mosaic.engine import recover
from mosaic.ledger import Ledger
from mosaic.workspace import canonical, digest, git

from .native import apply_bytes, checkout, python, read, run, upstream_diff
from .sources import CASES, DATA, LOCK, build_pool, candidates, prepare


def main():
    case = "11206"
    lock = json.loads(LOCK.read_text())
    prepare(lock, case)
    pool = candidates(lock, [case])[case]
    probe = str(Path(__file__).with_name("decimal_check.py").resolve())
    names = ["tiny", "tiny-comma", "unbounded", "ordinary", "whole", "negative"]
    out = Path(tempfile.mkdtemp(prefix="revision-", dir=DATA))
    print(out, flush=True)
    with checkout(case, tests=False) as src:
        base, inputs = build_pool(case, src, pool)
        repo = out / "source"
        for name, body in base.items():
            path = repo / name
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_bytes(body.encode())
        git(repo, "init", "-q", "-b", "main")
        git(repo, "add", ".")
        git(
            repo, "-c", "user.name=Local", "-c", "user.email=local@localhost", "commit", "-qm", case
        )

        def args(mode):
            return [python(case), "-I", "-B", probe, mode, str(src), str(DATA / "deps")]

        def task(mode):
            return {
                "version": 1,
                "goal": "Render tiny decimals at the requested precision.",
                "paths": CASES[case],
                "epoch": lock["tasks"][case]["archive"],
                "timeout": 180,
                "probe": {"argv": args(mode), "names": names[:4] if mode == "original" else names},
            }

        with Ledger(out / "first", repo, task("original")) as first:
            for name, tree in inputs.items():
                first.record(name, "terminal", tree)
            old, where = recover(first, budget=12)
            bundle = first.export()
            print("First selection", old["status"], old.get("tree"), flush=True)
            audit(first, where / "report.json")
        with checkout(case, tests=True) as gate:
            apply_bytes(gate, (where / "solution.patch").read_bytes())
            failed = run(case, gate, "oracle")
            if failed.get("passed") is not False or not failed.get("failed"):
                raise ValueError(f"rejection not reproduced: {failed}")
        with Ledger(out / "revision", repo, task("revised")) as second:
            count = second.ingest(bundle, "old", retest=True)
            if count != 10:
                raise ValueError("input pool changed")
            result, folder = recover(second, budget=24)
            audit(second, folder / "report.json")
            print(
                "Revised",
                result["status"],
                result["first_hit"],
                result["attempts"],
                folder,
                flush=True,
            )
            if not result.get("new_over_failed_pool"):
                raise ValueError("no new passing tree")
        payload = (folder / "solution.patch").read_bytes()
        checks = []
        for _ in range(2):
            with checkout(case, tests=True) as gate:
                apply_bytes(gate, payload)
                if digest(read(gate, case)) != result["tree"]:
                    raise ValueError("replay mismatch")
                checks.append(run(case, gate, "oracle"))
                print("Upstream", checks[-1].get("passed"), flush=True)
        with checkout(case, tests=False) as gold, checkout(case, tests=False) as current:
            apply_bytes(gold, upstream_diff(case, False))
            apply_bytes(current, payload)
            proc = subprocess.run(
                [*args("audit"), str(current), str(gold)],
                timeout=240,
                check=True,
                capture_output=True,
                text=True,
            )
            differential = json.loads(proc.stdout)
        record = {
            "input": digest(bundle),
            "pool": pool,
            "original": digest(old),
            "rejection": failed,
            "revised": digest(result),
            "patch": digest(payload),
            "checks": checks,
            "differential": differential,
        }
        (out / "review.json").write_text(canonical(record) + "\n")
        print(differential)


if __name__ == "__main__":
    main()
