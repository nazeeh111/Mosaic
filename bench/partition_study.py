"""Compare measured logical routing with reduction and two ordinary search strategies."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import resource
import subprocess
import tempfile
import time
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path

from mosaic.adapters import _mini
from mosaic.edits import Space, bits
from mosaic.engine import solve
from mosaic.workspace import digest

from .evidence import read, save
from .native import apply_bytes, python
from .partition import proposals, regions
from .sources import DATA, apply, prepare, source, unpack
from .study import atomic, patch

HERE = Path(__file__).resolve().parent
TASKS = read(HERE / "partition-input.json")
ROOT = DATA / "regression-states" / "verified"
CAP = 12
SEED = 378


def fetch(case):
    row = TASKS[case]
    prepare({"tasks": TASKS}, case)
    key = row["id"]
    split = read(HERE / "regression-states.json")["archives"]["verified"]
    repo = f"https://raw.githubusercontent.com/SWE-bench/{split['repo']}/{split['revision']}"
    submitted = source(f"{repo}/logs/{key}/patch.diff", row["patch"], ROOT / f"{case}.patch")
    trace = source(f"{repo}/trajs/{key}.traj.json", row["trajectory"], ROOT / f"{case}.trajectory")
    events, info = _mini(json.loads(trace), row["paths"])
    if (
        not events
        or events[-1][0] != "terminal"
        or events[-1][1].strip() != submitted.decode().strip()
    ):
        raise ValueError("terminal mismatch")
    report = ROOT / (key + ".json")
    raw = report.read_bytes()
    if (
        hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
        != split["available"][key]
    ):
        raise ValueError("report changed")
    labels = json.loads(raw)[key]["tests_status"]
    if labels["FAIL_TO_PASS"]["failure"] or not labels["PASS_TO_PASS"]["failure"]:
        raise ValueError("unexpected input")
    return submitted, info, labels


@contextmanager
def checkout(case):
    with tempfile.TemporaryDirectory(prefix="mosaic-django-") as folder:
        root = Path(folder).resolve()
        unpack(case, root)
        changes = []
        for row in read(DATA / "upstream" / f"{case}.files"):
            name = row["filename"]
            if name.startswith("tests/") and name.endswith(".py"):
                if row["status"] != "modified":
                    raise ValueError("expected a changed fixture")
                changes.append(f"--- a/{name}\n+++ b/{name}\n" + row["patch"] + "\n")
        apply_bytes(root, "".join(changes).encode())
        yield root


def invoke(case, root, request):
    t = time.monotonic()
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    driver = "partial_driver.py" if "modules" in request else "partition_driver.py"
    response = subprocess.run(
        [python(case), "-I", "-B", HERE / driver],
        input=json.dumps({**request, "case": case, "dependencies": str(DATA / "deps")}).encode(),
        cwd=root,
        capture_output=True,
        timeout=600,
        check=False,
        env={"HOME": str(root), "PATH": os.defpath, "LANG": "C", "TZ": "UTC"},
    )
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    timing = {
        "seconds": time.monotonic() - t,
        "cpu": after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime,
    }
    if response.returncode:
        return {**timing, "error": response.stderr.decode(errors="replace")[-1000:]}
    return {**timing, **json.loads(response.stdout)}


def restore(root, tree):
    for path, value in tree.items():
        (root / path).write_bytes(value.encode())


def get_tree(root, case):
    return {p: (root / p).read_bytes().decode() for p in TASKS[case]["paths"]}


def reduce(space, query, targets):
    """Keep the target fix while removing chunks of the submitted edit set."""
    mask = space.originals[0]
    size = 2
    attempted = {0, mask}
    while mask:
        blocks = list(bits(mask))
        if len(blocks) < 2:
            break
        size = min(len(blocks), size)
        chunks = [
            sum(blocks[i * len(blocks) // size : (i + 1) * len(blocks) // size])
            for i in range(size)
        ]
        for trial in [mask ^ m for m in chunks] + chunks:
            if trial in attempted or not space.valid(trial):
                continue
            attempted.add(trial)
            row = query(space.render(trial), {"chunks": size})
            if row is None:
                return
            if targets <= row:
                mask = trial
                size = max(2, size - 1)
                break
        else:
            if size == len(blocks):
                break
            size = min(len(blocks), size * 2)


def charges(records):
    return {"calls": len(records), **{k: sum(r[k] for r in records) for k in ("seconds", "cpu")}}


def trial(case, out):
    out.mkdir(parents=True, exist_ok=True)
    supplied, stats, report = fetch(case)
    identity = {
        "task": TASKS[case],
        "python": subprocess.check_output([python(case), "--version"], text=True).strip(),
        "files": {
            p.name: digest(p.read_bytes())
            for p in [
                Path(__file__),
                HERE / "partition.py",
                HERE / "partition_driver.py",
                *sorted((HERE.parent / "mosaic").glob("*.py")),
            ]
        },
        "seed": SEED,
        "budget": CAP,
    }
    if (out / "identity.json").exists() and read(out / "identity.json") != identity:
        raise ValueError("experiment changed")
    atomic(out / "identity.json", identity)
    if (out / "summary.json").exists():
        return read(out / "summary.json")
    target_names = set(report["FAIL_TO_PASS"]["success"])
    regressions = set(report["PASS_TO_PASS"]["failure"])
    public_names = sorted(target_names | regressions)
    all_names = public_names + sorted(report["PASS_TO_PASS"]["success"])
    records = {}
    bill = {}
    trees = {}
    with checkout(case) as root:
        base = get_tree(root, case)
        donor = apply(base, supplied.decode())
        stage = time.monotonic()
        sites = regions(base, donor)
        alignment_s = time.monotonic() - stage
        a, b = digest(base), digest(donor)
        info = {
            "case": case,
            "base": a,
            "submitted": b,
            "identity": digest(identity),
            "calls": stats["api_calls"],
            "price_field": stats["provider_cost_field"],
            "price_usd": None,
            "observed_span": stats["observed_span"],
            "sites": len(sites),
            "recovery_model_calls": 0,
        }

        def measure(tree, mode):
            key = digest(tree)
            trees[key] = tree
            name = mode + "-" + key
            if name in records:
                return records[name]
            request = {"names": public_names if mode in ("probe", "profile") else all_names}
            if mode == "profile":
                request.update(sites=list(map(asdict, sites)), side="left" if key == a else "right")
            path = out / (name + ".json")
            if path.exists():
                data = read(path)
            else:
                if get_tree(root, case) != base:
                    raise ValueError("unexpected starting point")
                if mode in ("gate", "repeat"):
                    with checkout(case) as clean:
                        if get_tree(clean, case) != base:
                            raise ValueError("changed pristine checkout")
                        if tree != base:
                            apply_bytes(clean, patch(base, tree))
                        if get_tree(clean, case) != tree:
                            raise ValueError("Git mismatch")
                        data = invoke(case, clean, request)
                        if get_tree(clean, case) != tree:
                            raise ValueError("test changed patch")
                else:
                    restore(root, tree)
                    try:
                        data = invoke(case, root, request)
                        if get_tree(root, case) != tree:
                            raise ValueError("test changed input")
                    finally:
                        restore(root, base)
                data.update(tree=key, mode=mode, patch=digest(patch(base, tree)))
                atomic(path, data)
            if (
                data["tree"] != key
                or data["mode"] != mode
                or data["patch"] != digest(patch(base, tree))
            ):
                raise ValueError("measurement mismatch")
            if "error" in data:
                if key in (a, b) or mode != "probe":
                    raise ValueError(f"{mode} error {key} {data['error'][-700:]}")
                records[name] = data
                bill[name] = {k: data[k] for k in ["seconds", "cpu", "tree", "mode", "patch"]}
                bill[name].update(passed=None, error_digest=digest(data["error"]))
                return data
            if data["skipped"] or not data["passed"]:
                raise ValueError("unscored tests")
            records[name] = data
            bill[name] = {k: data[k] for k in ["seconds", "cpu", "tree", "mode", "patch", "passed"]}
            return data

        # Validate both public sides and the whole original test contract.
        controls = [measure(t, "gate") for t in (base, donor)]
        inputs = [measure(t, "probe") for t in (base, donor)]
        for condition, (whole, part) in zip(
            [target_names, regressions], zip(controls, inputs, strict=True), strict=True
        ):
            if (
                set(whole["failed"]) != set(part["failed"])
                or {part["labels"][k] for k in part["failed"]} != condition
                or not part["passed"].items() <= whole["passed"].items()
            ):
                raise ValueError(f"control mismatch on {case}")
        if (
            inputs[0]["labels"] != inputs[1]["labels"]
            or controls[0]["labels"] != controls[1]["labels"]
        ):
            raise ValueError("test collection drift")
        names = sorted(inputs[0]["passed"])
        all_ids = sorted(controls[0]["passed"])
        targets = {n for n in names if inputs[0]["labels"][n] in target_names}
        info.update(public=names, targets=sorted(targets), full=all_ids)
        print(case, "calibrated", len(sites), len(names), len(all_ids), flush=True)
        profiles = [measure(t, "profile") for t in (base, donor)] if sites else []
        if any(control["passed"] != p["passed"] for control, p in zip(inputs, profiles)):
            raise ValueError("profiler changed verdict")

        def search(method):
            start = time.monotonic()
            elapsed = 0
            trace = []
            proposed = set()
            answer = None

            def query(tree, why):
                nonlocal answer, elapsed
                begin = time.monotonic()
                key = digest(tree)
                if answer or len(trace) >= CAP:
                    return None
                if key in (a, b) or key in proposed:
                    return set()
                proposed.add(key)
                data = measure(tree, "probe")
                elapsed += time.monotonic() - begin
                if "error" in data:
                    trace.append({"tree": key, "decision": why, "unknown": True})
                    return set()
                if sorted(data["passed"]) != names:
                    raise ValueError("different public checks")
                passed = {n for n, ok in data["passed"].items() if ok}
                trace.append({"tree": key, "decision": why})
                if len(passed) == len(names):
                    answer = key
                return passed

            if method == "partition":
                if sites:
                    for tree, why in proposals(
                        base,
                        donor,
                        sites,
                        profiles[0]["profile"],
                        profiles[1]["profile"],
                        set(names) - targets,
                        targets,
                    ):
                        if query(tree, why) is None:
                            break
            elif method == "reduce":
                reduce(Space(base, [donor]), query, targets)
            else:

                def check(tree, role):
                    key = digest(tree)
                    if key in (a, b):
                        passed = {n for n, v in inputs[int(key == b)]["passed"].items() if v}
                    else:
                        passed = query(tree, {"stage": role})
                        if "error" in records["probe-" + key]:
                            return {"passed": None}
                    return {"passed": sum(1 << i for i, n in enumerate(names) if n in passed)}

                result = solve(
                    Space(base, [donor]),
                    names,
                    check,
                    budget=CAP,
                    method=method,
                    seed=SEED,
                    reduce=False,
                )
                if result["attempts"] != len(trace):
                    raise ValueError("unexpected search charge")
            planning = time.monotonic() - start - elapsed
            if method == "partition":
                planning += alignment_s
            if (out / "sealed.json").exists():
                planning = read(out / "sealed.json")[method]["planner_s"]
            print(case, method, len(trace), str(answer)[:10], flush=True)
            return {
                "answer": answer,
                "trace": trace,
                "planner_s": planning,
                "public_cost": charges(inputs + [records["probe-" + r["tree"]] for r in trace]),
                "profile_cost": charges(profiles if method == "partition" else []),
            }

        methods = {m: search(m) for m in ("partition", "reduce", "adaptive", "evolve")}
        if (out / "sealed.json").exists() and read(out / "sealed.json") != methods:
            raise ValueError("choices changed")
        atomic(out / "sealed.json", methods)
        for m in methods.values():
            key = m["answer"]
            extra = []
            if key:
                tree = trees[key]
                extra.append(measure(tree, "gate"))
                if all(extra[0]["passed"].values()):
                    extra.append(measure(tree, "repeat"))
                if any(sorted(o["passed"]) != all_ids for o in extra):
                    raise ValueError("different full checks")
                (out / (key + ".patch")).write_bytes(patch(base, tree))
            m["accepted"] = len(extra) == 2 and all(all(o["passed"].values()) for o in extra)
            m["grade_cost"] = charges(controls + extra)
        info.update(methods=methods, evidence=bill)
        atomic(out / "summary.json", info)
        return info


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("fetch", "run", "evidence"))
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--root", type=Path, default=DATA / "partition-trials")
    args = parser.parse_args()
    cases = args.cases or list(TASKS)
    if set(cases) - TASKS.keys() or len(cases) != len(set(cases)):
        parser.error("expected distinct assigned cases")
    if args.stage == "fetch":
        for case in cases:
            fetch(case)
    elif args.stage == "run":
        for case in cases:
            result = trial(case, args.root / case)
            print(
                case,
                "accepted",
                [k for k, v in result["methods"].items() if v["accepted"]],
                flush=True,
            )
    else:
        save(args.root / "results.json", [read(args.root / c / "summary.json") for c in TASKS])


if __name__ == "__main__":
    main()
