"""Map the upstream changes to actual Django test methods and run sealed candidates."""

from __future__ import annotations

import argparse
import ast
import re
import time
from collections import defaultdict
from pathlib import Path

from mosaic.workspace import digest

from .evidence import read, require
from .fresh_pool import DATA, HERE, ROOT, TASKS, configure, load
from .fresh_search import run, run_candidate
from .native import apply_bytes
from .partial import upstream
from .partition_study import checkout
from .sources import prepare
from .study import atomic

SCRIPTS = (
    "fresh_gate",
    "fresh_search",
    "fresh_pool",
    "fresh_checks",
    "partial_driver",
    "partition_driver",
)


def touched(diff):
    """New-side lines in the unified test patch. Ignore context."""
    line = None
    for text in diff.splitlines():
        if text.startswith("@@ "):
            line = int(re.match(r"@@ .*?\+(\d+)", text)[1])
        elif text.startswith("+"):
            yield line
            line += 1
        elif not text.startswith(("-", "\\")):
            line += 1


def methods(case, root):
    groups = defaultdict(list)
    targets = []
    for file in read(DATA / "upstream" / (case + ".files")):
        path = file["filename"]
        if not path.startswith("tests/") or not path.endswith(".py"):
            continue
        module = ".".join(Path(path).with_suffix("").parts[1:])
        lines = set(touched(file["patch"]))
        for cls in ast.parse((root / path).read_bytes()).body:
            if not isinstance(cls, ast.ClassDef):
                continue
            tests = [
                node
                for node in cls.body
                if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")
            ]
            changed = [t for t in tests if not lines.isdisjoint(range(t.lineno, t.end_lineno + 1))]
            if not changed:
                continue
            for method in tests:
                label = f"{method.name} ({module}.{cls.name})"
                groups[module].append(label)
                if method in changed:
                    targets.append(label)
    require(targets, "no target tests")
    return {
        "modules": sorted(groups),
        "names": sorted(k for group in groups.values() for k in group),
        "targets": sorted(targets),
    }


def prepare_plan(case):
    folder = ROOT / case
    prepare(configure(), case)
    start = time.monotonic()
    with checkout(case) as root:
        plan = methods(case, root)
    path = folder / "methods.json"
    if not path.exists():
        atomic(path, plan)
    require(read(path) == plan, "changed test mapping")
    print(
        case,
        len(plan["names"]),
        len(plan["targets"]),
        plan["targets"],
        round(time.monotonic() - start, 2),
        flush=True,
    )


def outcome(root, case, plan, base, tree, *, public=False):
    script = HERE / ("fresh_checks.py" if public else "partial_driver.py")
    request = None if public else {**plan, "case": case, "dependencies": str(DATA / "deps")}
    return run_candidate(root, base, tree, lambda: run(case, root, script, request))


def grade(case, folder, *, controls):
    require((ROOT / case / "methods.json").exists(), "map the gate before executing")
    if not controls:
        require(all((ROOT / c / "public/sealed.json").exists() for c in TASKS), "unsealed searches")
    prepare(configure(), case)
    plan = read(ROOT / case / "methods.json")
    require(plan == read(HERE / "fresh-methods.json")[case], "not the published mapping")
    pool, base, inputs = load(case)
    folder.mkdir(parents=True, exist_ok=True)
    public = ROOT / case / "public"
    pin = {
        "task": TASKS[case],
        "plan": plan,
        "pool": digest(pool),
        "scripts": {n: digest((HERE / (n + ".py")).read_bytes()) for n in SCRIPTS},
    }
    lock = folder / "identity.json"
    if not lock.exists():
        atomic(lock, pin)
    require(read(lock) == pin, "changed grade protocol")

    def check(root, key, tree, public=False):
        out = folder / (key + ".json")
        if not out.exists():
            start = time.monotonic()
            record = outcome(root, case, plan, base, tree, public=public)
            record["elapsed"] = time.monotonic() - start
            atomic(out, record)
        record = read(out)
        require(record["tree"] == digest(tree), "identity")
        if "error" in record:
            print(case, key, record["error"], record.get("tail", "")[-580:], flush=True)
            return None
        if public:
            print(case, key, record["checks"], flush=True)
            return all(record["checks"].values())
        require(set(record["labels"].values()) == set(plan["names"]), "missing checks")
        print(
            case,
            key[:12],
            len(record["passed"]),
            len(record["failed"]),
            len(record["skipped"]),
            round(record["seconds"], 2),
            flush=True,
        )
        targets = {k for k, name in record["labels"].items() if name in plan["targets"]}
        if targets.intersection(record["skipped"]):
            return None
        if key == "negative" and not targets.intersection(record["failed"]):
            return None
        return not record["failed"] and bool(record["passed"])

    start = time.monotonic()
    with checkout(case) as root:
        setup = folder / "setup.json"
        if not setup.exists():
            atomic(setup, {"seconds": time.monotonic() - start})
        require(methods(case, root) == plan, "different tests")
        apply_bytes(root, upstream(case))
        reference = {p: (root / p).read_text() for p in base}
        for name, value in base.items():
            (root / name).write_bytes(value.encode())
        negative = check(root, "negative", base)
        positive = check(root, "positive", reference)
        probe = check(root, "public-reference", reference, public=True)
        if controls:
            return
        seal = read(public / "sealed.json")
        require(seal["base"] == digest(base) and seal["inputs"] == list(inputs), "pool drift")
        selection = {r["winner"] for r in seal["methods"].values() if r["winner"]}
        evidence = {}
        if negative is False and positive:
            for key in [*inputs, *sorted(selection - inputs.keys())]:
                value = inputs[key] if key in inputs else read(public / ("answer-" + key + ".json"))
                require(digest(value) == key, "nominated different bytes")
                evidence[key] = check(root, key, value)
    for key in sorted(selection):
        if evidence.get(key):
            start = time.monotonic()
            with checkout(case) as root:
                again = folder / ("checkout-" + key + ".json")
                if not again.exists():
                    atomic(again, {"seconds": time.monotonic() - start})
                check(root, "repeat-" + key, read(public / ("answer-" + key + ".json")))
    atomic(
        folder / "summary.json",
        {
            "negative": negative,
            "positive": positive,
            "public": probe,
            "seal": digest(seal),
            "graded": evidence,
        },
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=("map", "controls", "grade"))
    p.add_argument("cases", nargs="*")
    p.add_argument("--out", type=Path, default=ROOT / "gates")
    args = p.parse_args()
    for case in args.cases or TASKS:
        require(case in TASKS, "unexpected case")
        if args.stage == "map":
            prepare_plan(case)
        else:
            grade(case, args.out / case, controls=args.stage == "controls")


if __name__ == "__main__":
    main()
