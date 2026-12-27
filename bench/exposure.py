"""Replay coverage-directed transfers on the three calibrated Django tasks."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from mosaic.edits import Space
from mosaic.engine import solve
from mosaic.workspace import digest

from .challenge import execute
from .evidence import read, save
from .influence import proposals
from .native import apply_bytes
from .partition_challenge import SCRIPT
from .partition_study import (
    CAP,
    HERE,
    SEED,
    TASKS,
    charges,
    checkout,
    fetch,
    get_tree,
    invoke,
    restore,
)
from .sources import CASES, DATA, apply, build_pool, candidates, manifest
from .study import atomic, patch

ASSIGNED = ("16560", "16950", "11885")
POLICIES = ("transfer", "adaptive", "paired", "additive", "evolve", "consensus")
BASE = DATA / "influence"


def pools(cases):
    pin = manifest(expanded=True)
    pin["tasks"].update(TASKS)
    CASES.update({c: TASKS[c]["paths"] for c in cases})
    return candidates(pin, cases)


def earlier(case):
    return next(
        r
        for r in map(json.loads, (HERE / "results/partition.jsonl").read_bytes().splitlines())
        if r["case"] == case
    )


def product(case, pool, out, *, prepared=None):
    out.mkdir(exist_ok=True, parents=True)
    if prepared is None:
        control = earlier(case)
        supplied, _, labels = fetch(case)
        public = sorted(labels["FAIL_TO_PASS"]["success"] + labels["PASS_TO_PASS"]["failure"])
        full = public + sorted(labels["PASS_TO_PASS"]["success"])
        cap = CAP
    else:
        control = prepared
        supplied = (DATA / "partial" / (case + ".patch")).read_bytes()
        if digest(supplied) != TASKS[case]["patch"]:
            raise ValueError("terminal patch changed")
        public, full = control["target_names"], control["full_names"]
        cap = 8
    target = (1 << len(control["public"])) - 1
    with checkout(case) as root:
        base, legacy = build_pool(case, root, pool)
        submitted = apply(base, supplied.decode())
        a, b = digest(base), digest(submitted)
        if (a, b) != (control["base"], control["submitted"]):
            raise ValueError("control mismatch")
        pin = {
            "case": case,
            "pool": pool,
            "prior": digest(control),
            "budget": cap,
            "seed": SEED,
            "scripts": {
                p.name: digest(p.read_bytes())
                for p in [
                    Path(__file__),
                    HERE / "influence.py",
                    HERE / "line_profile.py",
                    HERE / "partition_driver.py",
                    HERE / "partition_study.py",
                    SCRIPT,
                    *sorted((HERE.parent / "mosaic").glob("*.py")),
                ]
            },
        }
        if (out / "pin.json").exists() and read(out / "pin.json") != pin:
            raise ValueError("experiment changed")
        atomic(out / "pin.json", pin)
        if (out / "results.json").exists():
            saved = read(out / "results.json")
            if saved["pin"] != digest(pin):
                raise ValueError("different result")
            return saved
        records = {}
        versions = {a: base, b: submitted}
        versions.update({digest(v): v for v in legacy.values()})
        inputs = [k for k in versions if k != a]
        evidence = control["evidence"]

        def observe(tree, mode):
            key = digest(tree)
            versions[key] = tree
            tag = mode + "-" + key
            if tag in records:
                return records[tag]
            original = key in (a, b) and mode in ("probe", "gate")
            path = out / (tag + ".json")
            if original:
                row = evidence[tag]
                row = {**row, "inherited": True}
            elif path.exists():
                row = read(path)
            else:
                stage = {"names": full if mode in ("gate", "repeat") else public}
                if prepared is not None:
                    stage["modules"] = TASKS[case]["modules"]
                if mode == "profile":
                    stage["coverage"] = list(base)
                if get_tree(root, case) != base:
                    raise ValueError("altered baseline")
                if mode == "repeat":
                    with checkout(case) as tmp:
                        apply_bytes(tmp, patch(base, tree))
                        if get_tree(tmp, case) != tree:
                            raise ValueError("Git replay failed")
                        raw = invoke(case, tmp, stage)
                        if get_tree(tmp, case) != tree:
                            raise ValueError("mutated tree")
                else:
                    restore(root, tree)
                    try:
                        raw = invoke(case, root, stage)
                        if get_tree(root, case) != tree:
                            raise ValueError("mutated tree")
                    finally:
                        restore(root, base)
                row = {k: raw[k] for k in ("cpu", "seconds")}
                skipped = (
                    control["evidence"]["gate-" + a].get("skipped", [])
                    if mode in ("gate", "repeat")
                    else []
                )
                if raw.get("error") or raw.get("skipped", []) != skipped:
                    row.update(passed=None, error_digest=digest(raw))
                else:
                    row["passed"] = raw["passed"]
                    if mode == "profile":
                        row["profile"] = raw["profile"]
                row.update(tree=key, mode=mode, patch=digest(patch(base, tree)))
                atomic(path, row)
            if (
                row["tree"] != key
                or row["mode"] != mode
                or row["patch"] != digest(patch(base, tree))
            ):
                raise ValueError("measurement identity")
            expected = control["full" if mode in ("gate", "repeat") else "public"]
            if row["passed"] is not None and sorted(row["passed"]) != expected:
                raise ValueError("different test set")
            records[tag] = row
            return row

        def value(row):
            if row["passed"] is None:
                return None
            return sum(1 << i for i, n in enumerate(control["public"]) if row["passed"][n])

        def search(group, policy, ids):
            trace = []
            profiles = {}
            trees = [versions[k] for k in ids]
            for key in [a, *ids]:
                observe(versions[key], "probe")
            profile = policy == "transfer" and (
                prepared is None or not any(value(records["probe-" + k]) == target for k in ids)
            )
            if profile:
                for key in [a, *ids]:
                    row = observe(versions[key], "profile")
                    measured = records["probe-" + key]
                    if (
                        row["passed"] != measured["passed"]
                        and row["passed"] is not None
                        and measured["passed"] is not None
                    ):
                        raise ValueError("profile drift")
                    if row["passed"] is not None and measured["passed"] is not None:
                        profiles[key] = row["profile"]
            start = time.monotonic()
            testing = 0.0
            space = Space(base, trees)

            def check(tree, role):
                nonlocal testing
                start = time.monotonic()
                row = observe(tree, "probe")
                testing += time.monotonic() - start
                trace.append(row["tree"])
                return {"passed": value(row)}

            origins = []
            if policy != "transfer":
                result = solve(
                    space,
                    control["public"],
                    check,
                    method=policy,
                    seed=SEED,
                    budget=cap,
                    reduce=False,
                )
                answer = (
                    digest(space.render(result["winner"])) if result["winner"] is not None else None
                )
                count = result["attempts"]
            else:
                masks = dict(zip([a, *ids], [0, *space.originals], strict=True))
                rows = {m: value(records["probe-" + k]) for k, m in masks.items() if k in profiles}
                trace.extend(masks)
                answer = next((k for k in ids if value(records["probe-" + k]) == target), None)
                if not answer:
                    for mask, why in proposals(
                        space, rows, {masks[k]: p for k, p in profiles.items()}
                    ):
                        proposal = space.render(mask)
                        key = digest(proposal)
                        if key in trace:
                            continue
                        origins.append(why)
                        if check(proposal, "search")["passed"] == target:
                            answer = key
                            break
                        if len(origins) >= cap:
                            break
                count = len(origins)
            planner = time.monotonic() - start - testing
            if len(trace) != len(set(trace)) or len(trace) != 1 + len(ids) + count:
                raise ValueError("attempt accounting")
            sealed = out / f"{group}.json"
            if sealed.exists():
                planner = read(sealed)[policy]["planner_s"]
            print(case, group, policy, count, str(answer)[:10], flush=True)
            return {
                "trace": trace,
                "answer": answer,
                "attempts": count,
                "decisions": origins,
                "profiled": [a, *ids] if profile else [],
                "planner_s": planner,
            }

        groups = {"one": [b], "pool": inputs} if prepared is None else {"pool": inputs}
        summary = {
            "case": case,
            "prior": pin["prior"],
            "pin": digest(pin),
            "eligibility": pool,
            "base": a,
            "submitted": b,
            "inputs": inputs,
            "recovery_model_calls": 0,
        }
        for group, ids in groups.items():
            methods = POLICIES if group == "pool" else ("transfer",)
            if prepared is not None:
                methods = (*methods, "random")
            spec = {method: search(group, method, ids) for method in methods}
            file = out / f"{group}.json"
            if file.exists() and read(file) != spec:
                raise ValueError("changed nomination")
            atomic(file, spec)
            summary[group] = spec
        for key in [a, *inputs]:
            observe(versions[key], "gate")
        for group, ids in groups.items():
            for m in summary[group].values():
                key = m["answer"]
                grades = [records["gate-" + k] for k in [a, *ids]]
                all_failed = all(
                    g["passed"] is not None and not all(g["passed"].values()) for g in grades
                )
                ok = False
                if key:
                    test = observe(versions[key], "gate")
                    if key not in ids:
                        grades.append(test)
                    if test["passed"] and all(test["passed"].values()):
                        repeat = observe(versions[key], "repeat")
                        grades.append(repeat)
                        ok = bool(repeat["passed"] and all(repeat["passed"].values()))
                        (out / (key + ".patch")).write_bytes(patch(base, versions[key]))
                    if ok and case in ("16950", "16560"):
                        known = read(HERE / "results/partition-challenge.json")[case]
                        if digest(SCRIPT.read_bytes()) != known["fixture"]:
                            raise ValueError("changed extra tests")
                        path = out / ("additional-" + key + ".json")
                        if not path.exists():
                            restore(root, versions[key])
                            try:
                                values, timing = execute(case, root, SCRIPT)
                            finally:
                                restore(root, base)
                            atomic(path, {"digest": digest(values), "count": len(values), **timing})
                        m["additional"] = read(path)
                        m["matches_reference"] = m["additional"]["digest"] == known["reference"]
                m.update(
                    accepted=ok,
                    all_failed=all_failed,
                    novel=bool(ok and all_failed and key not in ids),
                    audit=charges(grades),
                    probes=charges([records["probe-" + k] for k in m["trace"]]),
                    profiling=charges([records["profile-" + k] for k in m["profiled"]]),
                )
        summary["evidence"] = {
            k: {
                **{name: field for name, field in v.items() if name != "profile"},
                **({"profile_hash": digest(v["profile"])} if "profile" in v else {}),
            }
            for k, v in records.items()
        }
        atomic(out / "results.json", summary)
        return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("fetch", "run", "evidence"))
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    cases = args.cases or list(ASSIGNED)
    if len(set(cases)) != len(cases) or set(cases) - set(ASSIGNED):
        parser.error("unknown case")
    if args.stage == "evidence":
        save(
            BASE / "summary.jsonl", [read(BASE / c / "results.json") for c in ASSIGNED], lines=True
        )
        return
    data = pools(cases)
    for case, pool in data.items():
        if args.stage == "fetch":
            fetch(case)
            review = BASE / "review" / case
            review.mkdir(exist_ok=True, parents=True)
            for key, v in pool.items():
                if "patch" in v:
                    path = review / (key + ".patch")
                    if path.exists() and path.read_bytes() != v["patch"].encode():
                        raise ValueError("different input")
                    path.write_bytes(v["patch"].encode())
        else:
            result = product(case, pool, BASE / case)
            print(
                case,
                "done",
                [(k, v["accepted"]) for k, v in result["pool"].items() if "accepted" in v],
                flush=True,
            )


if __name__ == "__main__":
    main()
