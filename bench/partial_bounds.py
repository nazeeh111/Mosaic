"""Run the visible alternatives on the two Django cases with a new passing submission."""

from __future__ import annotations

import argparse
import json
import resource
import subprocess
import tempfile
import time
from pathlib import Path

from mosaic.edits import bits, edits
from mosaic.workspace import digest

from .analogy import proposals
from .bounds import git_pairs, lines, recurring
from .evidence import read, require, save
from .lazy import materialize
from .native import apply_bytes, python
from .partial import CONFIG, ROOT, TASKS
from .partition_study import checkout, get_tree, invoke, restore
from .sources import DATA, apply
from .study import atomic, patch

CASES = ("13406", "14140")
OUT = DATA / "partial-bounds"


def prepare(case, folder, trial):
    space = materialize(case, CONFIG[case], trial, ROOT, ROOT / (case + ".patch"))
    base = space.base
    versions = {digest(space.render(m)): space.render(m) for m in space.originals}
    by_patch = {
        row["sha256"]: versions[row["tree"]]
        for row in trial["eligibility"].values()
        if "tree" in row
    }
    by_patch[CONFIG[case]["patch"]] = versions[trial["submitted"]]
    known = {*versions, digest(base)}
    methods = {}

    def register(name, started, raw, counts):
        order = [k for k in raw if k not in known]
        keep = order if len(order) <= 128 else sorted(order)[:128]
        for key in keep:
            artifact = folder / (key + ".patch")
            delta = patch(base, raw[key])
            if not artifact.exists():
                artifact.write_bytes(delta)
            require(artifact.read_bytes() == delta, "changed construction")
        methods[name] = {
            **counts,
            "total": len(raw),
            "already_seen": len(raw) - len(order),
            "proposals": keep,
            "truncated": len(order) > len(keep),
            "seconds": time.monotonic() - started,
        }

    with tempfile.TemporaryDirectory(prefix="mosaic-merges-") as t:
        start = time.monotonic()
        merges, counts = git_pairs(base, list(versions.values()), Path(t))
        register("git", start, merges, counts)
    for name, fn in (("tokens", edits), ("lines", lines)):
        start = time.monotonic()
        candidates, counts = recurring(base, by_patch.values(), fn)
        register(name, start, candidates, counts)
    start = time.monotonic()
    drops = {}
    attempts = 0
    for parent in space.originals:
        for bit in bits(parent):
            candidate = space.render(parent ^ bit)
            drops[digest(candidate)] = candidate
            attempts += 1
    register("drop", start, drops, {"attempts": attempts})
    if case == "13406":
        start = time.monotonic()
        plan = read(DATA / "analogy" / case / "plan.json")
        static = {digest(tree): tree for tree, _ in proposals(base, versions[plan["pivot"]])}
        register("assignment", start, static, {})
        require(
            methods["assignment"]["proposals"][:4]
            == [e["tree"] for e in plan["options"]["structural"]],
            "first four changed",
        )
    return {
        "case": case,
        "source": digest(trial),
        "methods": methods,
        "inputs": len(versions),
        "git": subprocess.check_output(["git", "--version"], text=True).strip(),
    }


def grade(case, root, settings):
    started = time.monotonic()
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    try:
        raw = invoke(
            case, root, {"names": settings["full_names"], "modules": CONFIG[case]["modules"]}
        )
    except subprocess.TimeoutExpired as exc:
        after = resource.getrusage(resource.RUSAGE_CHILDREN)
        raw = {
            "error": "timeout",
            "timeout": exc.timeout,
            "seconds": time.monotonic() - started,
            "cpu": after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime,
        }
    values = raw.get("passed")
    if (
        raw.get("error")
        or sorted(values or {}) != settings["full"]
        or raw.get("skipped", []) != settings["evidence"]["gate-" + settings["base"]]["skipped"]
    ):
        values = None
    result = {
        "seconds": raw["seconds"],
        "cpu": raw["cpu"],
        "failed": None if not values else sorted(k for k, v in values.items() if not v),
        "record": digest(raw),
    }
    if "timeout" in raw:
        result["timeout"] = raw["timeout"]
    return result


def assess(case, folder, settings, plan):
    records = {}
    keys = sorted({k for group in plan["methods"].values() for k in group["proposals"]})
    with checkout(case) as root:
        original = get_tree(root, case)
        require(digest(original) == settings["base"], "wrong base")
        for i, key in enumerate(keys):
            delta = (folder / (key + ".patch")).read_bytes()
            dest = folder / (key + ".json")
            if not dest.exists():
                apply_bytes(root, delta)
                require(digest(get_tree(root, case)) == key, "wrong Git application")
                trial = grade(case, root, settings)
                require(digest(get_tree(root, case)) == key, "source changed")
                restore(root, original)
                atomic(dest, {"tree": key, "patch": digest(delta), "trial": trial})
            row = read(dest)
            require((row["tree"], row["patch"]) == (key, digest(delta)), "changed proposal")
            if row["trial"]["failed"] == [] and "repeat" not in row:
                with checkout(case) as fresh:
                    apply_bytes(fresh, delta)
                    require(digest(get_tree(fresh, case)) == key, "wrong confirmation")
                    row["repeat"] = grade(case, fresh, settings)
                    require(digest(get_tree(fresh, case)) == key, "source changed")
                atomic(dest, row)
            records[key] = row
            print(case, i + 1, len(keys), key[:7], row["trial"]["failed"] == [], flush=True)
    save(folder / "summary.json", {"plan": plan, "records": records, "recovery_model_calls": 0})


def check_syntax(case, folder, trial):
    """Diagnose missing grades without executing submitted programs."""
    results = read(folder / "summary.json")
    require(results["plan"]["source"] == digest(trial), "different inputs")
    space = materialize(case, CONFIG[case], trial, ROOT, ROOT / (case + ".patch"))
    targets = {trial["base"]: space.base}
    for key, record in results["records"].items():
        if record["trial"]["failed"] is None or "repeat" in record:
            delta = (folder / (key + ".patch")).read_bytes()
            require(digest(delta) == record["patch"], "changed patch")
            targets[key] = apply(space.base, delta.decode())
    require(all(key == digest(tree) for key, tree in targets.items()), "changed tree")
    script = """
import json, sys
output = {}
for key, tree in json.load(sys.stdin).items():
    errors = []
    for name, content in sorted(tree.items()):
        try:
            compile(content.encode(), name, 'exec', dont_inherit=True)
        except SyntaxError as exc:
            errors.append([name, exc.lineno, type(exc).__name__])
    output[key] = errors
print(json.dumps({'python': sys.version.split()[0], 'errors': output}))
"""
    start = time.monotonic()
    raw = subprocess.check_output(
        [python(case), "-IB", "-c", script], input=json.dumps(targets).encode(), timeout=120
    )
    record = json.loads(raw)
    record.update(seconds=time.monotonic() - start, case=case, source=digest(results))
    require(not record["errors"][trial["base"]], "base does not compile")
    save(folder / "syntax.json", record)
    print(case, record, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["prepare", "run", "syntax"])
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    TASKS.update(CONFIG)
    for case in args.cases or CASES:
        require(case in CASES, "unexpected case")
        history = ROOT / "study" / case
        trial = read(history / "results.json")
        control = read(history / "calibration.json")
        require(digest(control) == trial["prior"], "control drift")
        folder = OUT / case
        folder.mkdir(exist_ok=True, parents=True)
        path = folder / "plan.json"
        if args.stage == "prepare" and not path.exists():
            atomic(path, prepare(case, folder, trial))
        plan = read(path)
        require(plan["source"] == digest(trial), "input drift")
        print(case, {k: len(v["proposals"]) for k, v in plan["methods"].items()}, flush=True)
        if args.stage == "run":
            assess(case, folder, control, plan)
        elif args.stage == "syntax":
            check_syntax(case, folder, trial)


if __name__ == "__main__":
    main()
