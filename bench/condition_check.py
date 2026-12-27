"""Post-selection check on 14140. Reuse no analytic predictions as test verdicts."""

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

CASE = "14140"
SCRIPT = Path(__file__).with_name("query_conditions.py").resolve()


def errors(rows):
    failures = []
    shapes = []
    for key, record in rows.items():
        if not record["canonical"]:
            shapes.append(key)
        for method, result in record["results"].items():
            if result != record["direct"]:
                failures.append((key, method))
    return failures, shapes


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input", type=Path, help="additional separately nominated patch")
    p.add_argument("--root", type=Path, default=DATA / "conditions")
    p.add_argument(
        "--nested",
        action="store_true",
        help="compare the repeated alternatives on the child-count follow-up",
    )
    args = p.parse_args()
    dest = args.root / "nested" if args.nested else args.root
    script = SCRIPT.with_name("query_nested.py") if args.nested else SCRIPT
    dest.mkdir(exist_ok=True, parents=True)
    TASKS.update(CONFIG)
    folder = ROOT / "study" / CASE
    trial = read(folder / "results.json")
    control = read(folder / "calibration.json")
    require(digest(control) == trial["prior"], "wrong prior")
    answer = trial["pool"]["adaptive"]["answer"]
    require(trial["pool"]["adaptive"]["novel"], "expected confirmed search result")
    submissions = (ROOT / (CASE + ".patch")).read_bytes()
    recovered = (folder / (answer + ".patch")).read_bytes()
    positive = upstream(CASE)
    require(digest(positive) == control["reference_patch"], "different reference")
    require(digest(submissions) == CONFIG[CASE]["patch"], "different terminal")
    require(digest(recovered) == trial["evidence"]["gate-" + answer]["patch"], "different answer")
    targets = {
        "base": (b"", trial["base"]),
        "submitted": (submissions, trial["submitted"]),
        "recovered": (recovered, answer),
        "repeat": (recovered, answer),
    }
    if args.input:
        alternate = args.input.read_bytes()
        targets.update({"revised": (alternate, None), "revised-repeat": (alternate, None)})
    if args.nested:
        data = DATA / "partial-bounds" / CASE
        scores = read(data / "summary.json")
        winners = [
            k for k, v in scores["records"].items() if v.get("repeat", {}).get("failed") == []
        ]
        require(
            len(winners) == 1 and winners[0] in scores["plan"]["methods"]["drop"]["proposals"],
            "unexpected deletion results",
        )
        tree = winners[0]
        payload = (data / (tree + ".patch")).read_bytes()
        require(digest(payload) == scores["records"][tree]["patch"], "changed deletion candidate")
        targets.update({"drop": (payload, tree), "drop-repeat": (payload, tree)})
    targets.update({"reference": (positive, None), "reference-repeat": (positive, None)})
    events = {}
    with checkout(CASE) as root:
        original = get_tree(root, CASE)
        for label, (delta, identity) in targets.items():
            key = {"tree": identity, "script": digest(script.read_bytes()), "delta": digest(delta)}
            path = dest / (label + ".json")
            if not path.exists():
                require(get_tree(root, CASE) == original, "changed checkout")
                if delta:
                    apply_bytes(root, delta)
                tree = digest(get_tree(root, CASE))
                require(not identity or identity == tree, "wrong version")
                rows, timing = execute(CASE, root, script)
                require(digest(get_tree(root, CASE)) == tree, "mutated input")
                restore(root, original)
                atomic(path, {"identity": key, "tree": tree, "rows": rows, **timing})
            result = read(path)
            require(result["identity"] == key, "input drift")
            rows = result["rows"]
            failures, shapes = errors(rows)
            require(
                len(rows) == 48 and all(len(r["results"]) == 5 for r in rows.values()),
                "unfinished grid",
            )
            print(
                label,
                "query differences",
                len(failures),
                "noncanonical shapes",
                len(shapes),
                flush=True,
            )
            events[label] = result

    def direct(t):
        return {k: v["direct"] for k, v in t["rows"].items()}

    require(
        all(direct(r) == direct(events["base"]) for r in events.values()), "direct results changed"
    )
    for first, second in [
        ("recovered", "repeat"),
        ("reference", "reference-repeat"),
        ("revised", "revised-repeat"),
        ("drop", "drop-repeat"),
    ]:
        if first in events:
            require(events[first]["rows"] == events[second]["rows"], "unstable result")
    compact = {}
    for label, r in events.items():
        failures, shapes = errors(r["rows"])
        compact[label] = {k: v for k, v in r.items() if k != "rows"}
        compact[label].update(
            observations=digest(r["rows"]),
            shapes=shapes,
            differences={f"{test}/{op}": r["rows"][test]["results"][op] for test, op in failures},
        )
    save(
        dest / ("updated.json" if args.input else "summary.json"),
        {
            "case": CASE,
            "trial": digest(trial),
            "direct": direct(events["base"]),
            "methods": sorted(next(iter(events["base"]["rows"].values()))["results"]),
            "runs": compact,
        },
    )


if __name__ == "__main__":
    main()
