"""Run the post-nomination grid on the base, donor, independent fix and actual patch."""

from __future__ import annotations

import argparse
from pathlib import Path

from mosaic.workspace import digest

from .challenge import execute
from .evidence import read, require, save
from .native import apply_bytes
from .partial import CONFIG, ROOT, TASKS, upstream
from .partition_study import checkout, get_tree, restore
from .sources import DATA
from .study import atomic

CASE = "13406"
SCRIPT = Path(__file__).with_name("query_grid.py").resolve()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--controls", action="store_true")
    args = parser.parse_args()
    TASKS.update(CONFIG)
    folder = DATA / "analogy" / CASE
    out = folder / "extra"
    out.mkdir(parents=True, exist_ok=True)
    control = read(ROOT / "study" / CASE / "calibration.json")
    terminal = (ROOT / (CASE + ".patch")).read_bytes()
    require(digest(terminal) == CONFIG[CASE]["patch"], "terminal patch changed")
    candidates = {}
    if not args.controls:
        result = read(folder / "result.json")
        frozen = read(folder / "choices.json")
        for method, selection in result["methods"].items():
            item = selection["answer"]
            require(frozen[method]["answer"] == item, "changed decision")
            if selection["accepted"]:
                data = (folder / (item["tree"] + ".patch")).read_bytes()
                require(digest(data) == item["patch"], "changed solution")
                candidates[item["tree"]] = data
        require(candidates, "no accepted solution to check")
    records = {}
    with checkout(CASE) as repo:
        base = get_tree(repo, CASE)
        require(digest(base) == control["base"], "wrong base")

        def run(label, delta, expected=None):
            pin = {
                "patch": digest(delta),
                "fixture": digest(SCRIPT.read_bytes()),
                "base": control["base"],
            }
            path = out / (label + ".json")
            if not path.exists():
                if delta:
                    apply_bytes(repo, delta)
                tree = digest(get_tree(repo, CASE))
                answers, cost = execute(CASE, repo, SCRIPT)
                require(tree == digest(get_tree(repo, CASE)), "changed source")
                restore(repo, base)
                atomic(path, {"identity": pin, "tree": tree, "data": answers, **cost})
            row = read(path)
            require(
                row["identity"] == pin and (expected is None or row["tree"] == expected),
                "changed control",
            )
            records[label] = row
            print(label[:12], len(row["data"]), row["tree"][:9], flush=True)
            return row["data"]

        reference = upstream(CASE)
        require(digest(reference) == control["reference_patch"], "control changed")
        expected = run("reference", reference)
        require(
            len(expected) == 450 and run("reference-repeat", reference) == expected,
            "reference drift",
        )
        run("base", b"", control["base"])
        run("terminal", terminal, control["submitted"])
        for key, delta in candidates.items():
            require(run(key, delta, key) == run(key + "-repeat", delta, key), "candidate drift")

    report = {}
    for label, row in records.items():
        actual = row["data"]
        require(expected.keys() == actual.keys(), "different grid")
        mismatches = [k for k in expected if expected[k] != actual[k]]
        report[label] = {
            **{k: v for k, v in row.items() if k != "data"},
            "observations": digest(actual),
            "exceptions": [k for k, v in actual.items() if isinstance(v, dict)],
            "mismatches": mismatches,
        }
        print(
            label[:12],
            "mismatches",
            len(mismatches),
            "exceptions",
            len(report[label]["exceptions"]),
            flush=True,
        )
    if candidates:
        save(out / "summary.json", {"tests": len(expected), "results": report})


if __name__ == "__main__":
    main()
