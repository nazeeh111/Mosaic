"""Use a rejected argument as a constrained source of repair information."""

from __future__ import annotations

import argparse
import time
from pathlib import Path

from .binding import candidates, receipt
from .evidence import read, require, sha
from .fresh_gate import checkout, methods, outcome, upstream
from .fresh_pool import HERE, ROOT, configure, load
from .fresh_search import run, run_candidate
from .native import apply_bytes
from .sources import prepare
from .study import atomic, patch
from .verify_fresh import PLANS, RESULTS, read_gz

CASE = "14725"
DIRECTIONS = ("forward", "forward-reverse")
DEPENDENCIES = (
    "keyword_study",
    "binding",
    "observe_binding",
    "fresh_checks",
    "fresh_search",
    "fresh_gate",
    "fixtures/creation",
)


def discover(folder):
    folder.mkdir(parents=True, exist_ok=True)
    _, base, inputs = load(CASE)
    study = read_gz(RESULTS / "fresh-search.json.gz")[CASE]["public"]
    require(study["inputs"] == list(inputs) and study["base"] == sha(base), "pool changed")
    pin = {n: sha((HERE / (n + ".py")).read_bytes()) for n in DEPENDENCIES}
    meta = folder / "sources.json"
    if not meta.exists():
        atomic(meta, pin)
    require(read(meta) == pin, "implementation changed")
    source = ROOT / CASE / "source"
    preflight = folder / "exception.json"
    if not preflight.exists():
        start = time.monotonic()
        record = run_candidate(
            source, base, base, lambda: run(CASE, source, HERE / "observe_binding.py")
        )
        record["elapsed"] = time.monotonic() - start
        atomic(preflight, record)
    record = read(preflight)
    require(record["checks"] == study["measurements"][study["base"]]["checks"], "baseline drift")
    start = time.monotonic()
    choices = candidates(base, inputs, record["unbound"])
    elapsed = time.monotonic() - start
    require(choices, "no choices")
    plan = {
        "pool": sha(study),
        "source": sha(pin),
        "diagnostic": sha(record),
        "options": [receipt(c) for c in choices],
    }
    path = folder / "plan.json"
    if not path.exists():
        atomic(path, {**plan, "planning": elapsed})
    require(all(read(path)[k] == v for k, v in plan.items()), "different proposals")
    return base, source, study, choices


def materialize(folder):
    base, _, _, choices = discover(folder)
    print("diagnostic", read(folder / "exception.json")["unbound"])
    for item in choices:
        print(item.origin[:8], item.option, item.rank, flush=True)
        for variant, tree in item.variants.items():
            path = folder / (sha(tree) + ".patch")
            if not path.exists():
                path.write_bytes(patch(base, tree))
            require(path.read_bytes() == patch(base, tree), "changed patch")
            print(" ", variant, sha(tree)[:8])


def measure(folder):
    base, source, study, choices = discover(folder)
    records = {}
    accepted = None
    primary = []
    for index, item in enumerate(choices):
        for name in (*DIRECTIONS, "direct", "direct-reverse"):
            tree = item.variants[name]
            key = sha(tree)
            require(
                (folder / (key + ".patch")).read_bytes() == patch(base, tree), "review new patch"
            )
            path = folder / ("public-" + key + ".json")
            if not path.exists():
                start = time.monotonic()
                row = run_candidate(
                    source, base, tree, lambda: run(CASE, source, HERE / "fresh_checks.py")
                )
                row["elapsed"] = time.monotonic() - start
                atomic(path, row)
            row = read(path)
            require(row["tree"] == key, "different candidate")
            if "error" not in row:
                require(sorted(row["checks"]) == study["names"], "missing checks")
            if index == 0 and not accepted and name in DIRECTIONS:
                primary.append(key)
                if "error" not in row and all(row["checks"].values()):
                    accepted = key
            records[key] = {k: v for k, v in row.items() if k != "tail"}
            print(index, name, key[:8], row.get("checks", row.get("error")), flush=True)
    summary = {
        "selected": accepted,
        "trace": primary,
        "trials": records,
        "plan": sha(read(folder / "plan.json")),
    }
    path = folder / "sealed.json"
    if not path.exists():
        atomic(path, summary)
    require(read(path) == summary, "changed selection")


def grade(folder, extra=False):
    base, _, _, choices = discover(folder)
    seal = read(folder / "sealed.json")
    require(seal["plan"] == sha(read(folder / "plan.json")), "different study")
    key = seal["selected"]
    if not key:
        print("no nomination")
        return
    tree = next(t for t in choices[0].variants.values() if sha(t) == key)
    todo = (
        ("base", "answer", "reference", "reference-repeat", "answer-repeat")
        if extra
        else ("gate", "repeat")
    )
    for stage in todo:
        path = folder / (stage + ".json")
        if not path.exists():
            start = time.monotonic()
            with checkout(CASE) as root:
                require(methods(CASE, root) == PLANS[CASE], "different gate")
                if stage.startswith("reference"):
                    apply_bytes(root, upstream(CASE))
                    current = {p: (root / p).read_bytes().decode() for p in base}
                    for p, s in base.items():
                        (root / p).write_bytes(s.encode())
                elif stage == "base":
                    current = base
                else:
                    current = tree
                setup = time.monotonic() - start
                if extra:
                    driver = HERE / "fixtures/creation.py"
                    item = run_candidate(
                        root, base, current, lambda driver=driver: run(CASE, root, driver)
                    )
                    item["driver"] = sha(driver.read_bytes())
                else:
                    item = outcome(root, CASE, PLANS[CASE], base, current)
                item["checkout"] = setup
                item["elapsed"] = time.monotonic() - start - setup
                atomic(path, item)
        r = read(path)
        print(
            stage,
            r["tree"][:8],
            round(r["seconds"], 1),
            r.get("error"),
            r.get("failed"),
            flush=True,
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("prepare", "public", "grade", "challenge"))
    parser.add_argument("--out", type=Path, default=ROOT / "keyword")
    args = parser.parse_args()
    prepare(configure(), CASE)
    folder = args.out.resolve()
    if args.stage == "prepare":
        materialize(folder)
    elif args.stage == "public":
        measure(folder)
    else:
        grade(folder, extra=args.stage == "challenge")


if __name__ == "__main__":
    main()
