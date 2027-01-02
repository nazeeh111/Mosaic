"""Independent UTBoost checks at the intersection with the frozen nominees."""

from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path

from mosaic.workspace import git

from .evidence import require, sha
from .pcrr_controls import controls, roster
from .pcrr_decisions import cost, persist
from .pcrr_gate import FROZEN, LOCK, jobs, patch, record, source
from .pcrr_inputs import obtain
from .sources import apply

REV = "1b84ea3f9374226dada712ba8d1772d31389167e"
URL = f"https://raw.githubusercontent.com/uiuc-kang-lab/UTBoost/{REV}/assets/useful_scripts/augTest.json"
SUM = "66cc8846b3e7585853ef57deb39b1698acf4ad17d83c740968e0517fb9e46619"
NEW = "utils_tests.test_autoreload.TestIterModulesAndFiles.test_path_with_samba_mount"


def extra_tests(folder, key, current, change):
    if key.startswith("django__"):
        # The release starts at the base and also adds the benchmark's
        # test. Compute the incremental diff, verifying the original test
        # is unchanged. The SymPy addition applies on top of SWE-bench.
        original = (folder / "tests" / (key + ".diff")).read_bytes()
        require(sha(original) == LOCK[key]["tests"], "canonical test")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for p, text in current.items():
                dest = root / p
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(text.encode())
            git(root, "apply", "--no-index", "--reverse", "-", data=original)
            before = {p: (root / p).read_bytes().decode() for p in current}
    else:
        before = current
    updated = apply(before, change)
    for p, text in current.items():
        lines = iter(updated[p].splitlines())
        # The added Django method replaces an empty separator line.
        require(
            all(line in lines for line in text.splitlines() if line.strip()), "removed test code"
        )
    return patch(current, updated)


def run(folder, dest, data):
    tasks = roster(folder / "data")
    nominated = {
        a["case"]
        for a in FROZEN["assignments"]
        if any(row["answer"] for row in a["methods"].values())
    }
    require(
        nominated & data.keys() == {"django__django-11583", "sympy__sympy-17655"}, "intersection"
    )
    all_cost = []
    cases = {}
    for key in sorted(nominated & data.keys()):
        st, root, common, programs, rows = controls(folder, key, tasks[key])
        source(folder, tasks[key], False, LOCK[key]["archive"])
        tests = {p: (root / p).read_bytes().decode() for p in st["test_files"]}
        delta = extra_tests(folder, key, tests, data[key]["aug_test"])
        ids = sorted(rows[st["base"]]["passed"])
        if key.startswith("django__"):
            ids.append(NEW)
            augmented = [NEW]
        else:
            ids = common["names"]
            augmented = ["test_point", "test_point3D"]
        require(set(augmented) <= set(ids), "extra checks")
        (dest / key).mkdir(exist_ok=True, parents=True)
        req = {k: common[k] for k in ("case", "modules", "dependencies")}
        req.update(paths=st["paths"], tests=ids)
        trials, answers = jobs(folder, key, st, programs)
        results = {}
        for oid, body in (trials | answers).items():
            stats = []
            for role in ("extra", "repeat"):
                row = record(folder, dest, st, req, oid, body, role, extra=delta)
                all_cost.append(row["total"])
                require("error" not in row, "UTBoost adapter failed")
                stats.append(
                    {
                        "time": row["time"],
                        "total": row["total"],
                        "augmented_passed": sum(row["passed"][n] for n in augmented),
                        "all_passed": not row["failures"],
                        "verdicts": sha(row["passed"]),
                    }
                )
                if oid in trials or row["failures"]:
                    break
            results[oid] = stats
        cases[key] = {
            "delta": sha(delta),
            "checks": len(ids),
            "augmented": len(augmented),
            "programs": results,
        }
    return {
        "revision": REV,
        "file": SUM,
        "issues": len(nominated),
        "cost": cost(all_cost),
        "cases": cases,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--fetch", action="store_true")
    args = p.parse_args()
    root = args.root.resolve()
    changes = json.loads(obtain(root / "augTest.json", URL, args.fetch, expected=SUM))
    report = run(root, root / "utboost", changes)
    persist(args.output, report)
    print(report["cost"])
