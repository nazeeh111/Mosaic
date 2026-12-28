"""Test the guard rule on Requests 1142 and contrast it with two location-aware controls."""

from __future__ import annotations

import argparse
import json
import resource
import subprocess
import time
from pathlib import Path

from mosaic.edits import Space
from mosaic.workspace import digest

from .evidence import read
from .expand import CAP, SEED, identity, pin
from .native import HERE, apply_bytes, calibrate, checkout, python, upstream_diff
from .sources import DATA, build_pool, candidates, manifest, prepare
from .study import Measurements, atomic, patch
from .verify_transfer import require

CASE = "1142"
METHODS = ["adaptive", "paired", "additive", "greedy", "whole", "consensus", "evolve", "random"]
PATH = "requests/models.py"


def controls(base, inputs, measurements):
    """Give these diagnostics the site and categories the new operator found."""
    space = Space(base, list(inputs.values()), propagate=True)
    [(bit, site)] = [(b, s) for b, s in space.propagated.items() if s["kind"] == "scope"]
    trial = space.render(bit)
    require(site["action"] == "default" and site["path"] == PATH, "wrong intervention")
    scoped = "        if self.method not in ('GET', 'HEAD'):\n            self.headers['Content-Length'] = '0'"
    require(trial[PATH].count(scoped) == 1, "different scoped write")
    wide = "        if self.method in ('GET', 'HEAD'):\n            return\n        self.headers['Content-Length'] = '0'"
    single = scoped.replace("self.method ", "self.method.upper() ")
    require(
        "self.method.upper() not in ('GET', 'HEAD')" in space.items[site["origins"][1]].text,
        "different predicate",
    )
    for name, text in (("whole-guard", wide), ("single-source", single)):
        yield name, {PATH: trial[PATH].replace(scoped, text)}
    for key in list(inputs):
        rest = [v for k, v in inputs.items() if k != key]
        changed = Space(base, rest, propagate=True)
        retained = [b for b in changed.propagated if changed.render(b) == trial]
        measurements["withdraw"][key] = bool(retained)


def compare(folder):
    lock = manifest()
    prepare(lock, CASE)
    folder.mkdir(parents=True, exist_ok=True)
    version = identity(CASE, lock["submissions"], METHODS)
    version["driver"] = digest(Path(__file__).read_bytes())
    version["grid"] = digest((HERE / "request_grid.py").read_bytes())
    pin(folder / "identity.json", version)
    require(not (folder / "score.json").exists(), "already measured, verify existing file")
    start = time.monotonic()
    file = folder / "calibration.json"
    if not file.exists():
        atomic(file, calibrate(CASE))
    control = read(file)
    require(control["eligible"], "calibration failed")
    pool = candidates(lock, [CASE])[CASE]
    m = Measurements(CASE, folder)
    methods = []
    diagnostics = {"withdraw": {}}
    with checkout(CASE, tests=False) as root:
        m.base, inputs = build_pool(CASE, root, pool)
        require(digest(m.base) == control["base"] and len(inputs) == 6, "unexpected pool")
        pin(folder / "pool.json", pool)
        for enabled in (True, False):
            for method in METHODS:
                cpu = time.process_time()
                run = m.search(root, inputs, method, CAP, SEED, reduce=True, propagate=enabled)
                run.update(expanded=enabled, planner_cpu=time.process_time() - cpu)
                methods.append(run)
                print(method, enabled, run["status"], run["first_hit"], run["attempts"], flush=True)
        for name, tree in controls(m.base, inputs, diagnostics):
            verdict = m.observe(root, tree, "probe")
            passed = verdict["bits"] == 15
            methods.append(
                {
                    "method": name,
                    "expanded": True,
                    "solution": digest(tree) if passed else None,
                    "status": "recovered" if passed else "miss",
                    "first_hit": 1 if passed else None,
                    "attempts": 1,
                    "planner_cpu": 0,
                    "calls": 1,
                    "seconds": verdict["seconds"],
                    "cpu": verdict["cpu"],
                    "trace": [{"tree": digest(tree), "role": "search", "passed": verdict["bits"]}],
                }
            )
        sealed = folder / "sealed.json"
        if sealed.exists():
            for current, old in zip(methods, read(sealed), strict=True):
                for field in ("planner_seconds", "seconds", "planner_cpu"):
                    if field in current:
                        current[field] = old[field]
        pin(sealed, methods)
        pin(folder / "withdraw.json", diagnostics)
    # Never reveal the extended checks until all outcomes are sealed.
    all_failed = m.audit(inputs, methods)
    targets = {r["solution"] for r in methods if r["solution"]}
    targets.update(r["trace"][0]["tree"] for r in methods[-2:])
    controls_set = {digest(m.base), *(digest(t) for t in inputs.values())}
    rows = {}
    for key in ["reference", *sorted(controls_set | targets)]:
        runs = []
        for i in range(2 if key == "reference" or key in targets else 1):
            with checkout(CASE, tests=False) as root:
                payload = (
                    upstream_diff(CASE, False)
                    if key == "reference"
                    else patch(m.base, m.trees[key])
                )
                if payload:
                    apply_bytes(root, payload)
                path = folder / f"grid-{key}-{i}.json"
                if not path.exists():
                    cmd = [
                        python(CASE),
                        "-IB",
                        str(HERE / "request_grid.py"),
                        str(root),
                        str(DATA / "deps"),
                    ]
                    cpu = resource.getrusage(resource.RUSAGE_CHILDREN)
                    before = time.monotonic()
                    raw = subprocess.run(
                        cmd, cwd=root, capture_output=True, check=True, timeout=300
                    )
                    after = resource.getrusage(resource.RUSAGE_CHILDREN)
                    elapsed = time.monotonic() - before
                    value = json.loads(raw.stdout)
                    require(len(value) == 252, "incomplete grid")
                    atomic(
                        path,
                        {
                            "tree": key,
                            "patch": digest(payload),
                            "values": value,
                            "seconds": elapsed,
                            "cpu": after.ru_utime + after.ru_stime - cpu.ru_utime - cpu.ru_stime,
                        },
                    )
                row = read(path)
                require(row["tree"] == key and row["patch"] == digest(payload), "wrong grid input")
                if key == "reference" and i == 0:
                    pin(folder / "reference.json", row["values"])
                ref = read(folder / "reference.json")
                different = [
                    j for j, (x, y) in enumerate(zip(row["values"], ref, strict=True)) if x != y
                ]
                runs.append(
                    {
                        **{k: v for k, v in row.items() if k != "values"},
                        "different": different,
                        "digest": digest(row["values"]),
                    }
                )
                print("grid", key[:12], i, len(different), flush=True)
        rows[key] = runs
    require(len({r["digest"] for r in rows["reference"]}) == 1, "inconsistent reference")
    result = {
        "version": digest(version),
        "case": CASE,
        "base": digest(m.base),
        "all_failed_upstream": all_failed,
        "diagnostics": diagnostics,
        "methods": methods,
        "probes": m.probes,
        "upstream": m.tests,
        "grid": rows,
        "elapsed": time.monotonic() - start,
    }
    atomic(folder / "score.json", result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DATA / "guard-trial")
    compare(parser.parse_args().out.resolve())
