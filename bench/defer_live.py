"""Fresh, timed runs on all 14 eligible Django 14631 inputs. See DEFER.md."""

from __future__ import annotations

import json
import tempfile
import time
from pathlib import Path

from mosaic.audit import audit
from mosaic.control import certify
from mosaic.engine import recover
from mosaic.ledger import Ledger
from mosaic.workspace import digest, git

from .forms_audit import compare
from .native import python
from .probes import NAMES
from .sources import CASES, DATA, build_pool, candidates, manifest, prepare, unpack
from .study import atomic

HERE = Path(__file__).resolve().parent
CASE = "14631"


def setup(out):
    pin = manifest()
    prepare(pin, CASE)
    pool = candidates(pin, [CASE])[CASE]
    source = out / "base"
    unpack(CASE, source)
    base, trees = build_pool(CASE, source, pool)
    if len(trees) != 14:
        raise ValueError("expected the complete failure pool")
    repo = out / "source"
    for name, text in base.items():
        file = repo / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(text.encode())
    git(repo, "init", "-q", "-b", "main")
    git(repo, "add", ".")
    git(repo, "-c", "user.name=Test", "-c", "user.email=test@localhost", "commit", "-qm", CASE)

    def args(name, mode):
        return [python(CASE), "-I", "-B", str(HERE / name), *mode, str(source), str(DATA / "deps")]

    common = {
        "version": 1,
        "goal": "Use the bound field consistently during validation.",
        "paths": CASES[CASE],
        "timeout": 240,
        "epoch": pin["tasks"][CASE]["archive"],
    }
    spec = {
        **common,
        "probe": {"names": NAMES[CASE], "argv": args("forms_check.py", ["issue"])},
        "checks": {
            "validation": args("forms_check.py", ["regression"]),
            "file default": args("forms_retest.py", ["--mode", "example"]),
        },
    }
    gate = {
        **common,
        "checks": {"repeated validation": args("forms_retest.py", ["--mode", "heldout"])},
    }
    return trees, spec, gate


def experiment():
    out = Path(tempfile.mkdtemp(dir=DATA, prefix="defer-"))
    print("Live trials", out, flush=True)
    trees, spec, gate = setup(out)
    records = {}
    # Reverse the order of eager and delayed execution in the second block.
    order = [("adaptive", True), ("adaptive", False), ("paired", False), ("paired", True)]
    for arm, lazy in order:
        label = arm + ("-defer" if lazy else "-eager")
        public = {**spec, "defer": list(spec["checks"])} if lazy else spec
        with Ledger(out / label, out / "source", public) as log:
            for name, tree in trees.items():
                log.record(name, "terminal", tree)
            reply, directory = recover(log, budget=12, method=arm, seed=378)
            audit(log, directory / "report.json")
        row = records[label] = {
            k: reply.get(k)
            for k in (
                "status",
                "tree",
                "patch_sha256",
                "budget",
                "first_hit",
                "attempts",
                "wall_seconds",
                "single_deletion_minimal",
                "new_over_failed_pool",
                "cross_run_required",
            )
        }
        row.update(
            {
                k: reply["cost"][k]
                for k in (
                    "test_processes",
                    "test_wall_seconds",
                    "deferred_commands",
                    "resolutions",
                    "recovery_model_calls",
                    "total_agent_usd",
                )
            }
        )
        row["id"] = digest(reply)
        row["queries"] = [(q["tree"], q["passed"], q["unknown"]) for q in reply["trace"]]
        print(
            label,
            reply["status"],
            reply["attempts"],
            row["test_processes"],
            row["wall_seconds"],
            flush=True,
        )
    atomic(out / "sealed.json", records)
    for label, row in records.items():
        if not row["new_over_failed_pool"]:
            continue
        path = out / label / "results" / row["id"][:20]
        started = time.perf_counter()
        with Ledger(out / label) as log:
            receipt = certify(log, path / "report.json", gate)
        row["verification"] = receipt
        compare(path / "solution.patch", out / (label + ".json"))
        result = json.loads((out / (label + ".json")).read_bytes())
        for value in result.values():
            value.pop("examples")
        row["module"] = result
        row["verified"] = bool(
            receipt["new_over_failed_pool"]
            and result["proposal"]["files"] == result["upstream"]["files"]
            and not result["proposal"]["failed"]
            and not result["proposal"]["errors"]
            and result["proposal"]["executed"] == 120
            and result["proposal"]["tree"] == row["tree"]
        )
        row["verification_wall"] = time.perf_counter() - started
        print(label, "accepted", row["verified"], flush=True)
    atomic(out / "comparison.json", records)


if __name__ == "__main__":
    experiment()
