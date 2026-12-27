"""Register public nominations separately from fresh verification on Django."""

from __future__ import annotations

import argparse
import resource
import subprocess
import time

from mosaic.workspace import digest

from .analogy import proposals
from .evidence import read, require, save
from .native import apply_bytes
from .partial import CONFIG, ORDER, ROOT, TASKS
from .partition_study import charges, checkout, get_tree, invoke
from .sources import DATA, apply
from .study import atomic, patch

OUT = DATA / "analogy"
ARMS = ("structural", "profiled")


def nominate(case, folder, trial, control):
    """Use input IDs and public observations only. No reserved result breaks a tie."""
    ids = [trial["base"], *trial["inputs"]]
    probes = [trial["evidence"]["probe-" + k] for k in ids]
    public = control["public"]

    def bits(record):
        return sum(1 << i for i, n in enumerate(public) if record["passed"][n])

    known = {x["tree"]: bits(x) for x in probes if x["passed"] is not None}
    start = time.monotonic()
    before = known[ids[0]]
    pivot = max(
        (k for k in ids[1:] if k in known),
        key=lambda k: (known[k].bit_count(), (known[k] & ~before).bit_count()),
    )
    passed = known[pivot]
    gain = passed & ~before
    missing = (1 << len(public)) - 1
    for observed in known.values():
        missing &= ~observed
    request = {
        "case": case,
        "trial": digest(trial),
        "pivot": pivot,
        "gain": gain,
        "uncovered": missing,
        "inputs": charges(probes),
        "options": {name: [] for name in ARMS},
        "profiles": charges([]),
    }
    if not (missing and gain):
        request["skip"] = "no uncovered check or gain"
        return request
    if pivot == trial["submitted"]:
        file, sha = ROOT / (case + ".patch"), CONFIG[case]["patch"]
    else:
        name, entry = next(
            (k, v) for k, v in trial["eligibility"].items() if v.get("tree") == pivot
        )
        file, sha = ROOT / "review" / case / (name + ".patch"), entry["sha256"]
    require(digest(file.read_bytes()) == sha, "patch changed")
    with checkout(case) as repo:
        base = get_tree(repo, case)
    tree = apply(base, file.read_text())
    require(digest(base) == ids[0] and digest(tree) == pivot, "changed original")
    for method in ARMS:
        kwargs = {}
        if method == "profiled":
            if not request["options"]["structural"]:
                request["skip"] = "no matching assignment"
                break
            tag = "profile-" + pivot
            rec = read(ROOT / "study" / case / (tag + ".json"))
            published = trial["evidence"][tag]
            request["profiles"] = charges([published])
            if rec["passed"] is None:
                request["skip"] = "unknown profile"
                break
            require(
                rec["tree"] == pivot
                and rec["passed"] == trial["evidence"]["probe-" + pivot]["passed"]
                and digest(rec["profile"]) == published["profile_hash"],
                "profile changed",
            )
            kwargs = {
                "profile": rec["profile"],
                "passed": passed,
                "gain": gain,
                "uncovered": missing,
            }
        seen = set(ids)
        targets = request["options"][method]
        for candidate, why in proposals(base, tree, **kwargs):
            key = digest(candidate)
            if key in seen:
                continue
            seen.add(key)
            delta = patch(base, candidate)
            path = folder / (key + ".patch")
            if not path.exists():
                path.write_bytes(delta)
            require(
                path.read_bytes() == delta and apply(base, delta.decode()) == candidate,
                "patch mismatch",
            )
            targets.append({"tree": key, "patch": digest(delta), "decision": why})
            if len(targets) == 4:
                break
    request["prepare_s"] = time.monotonic() - start
    return request


def execute(case, folder, control, trial, plan):
    require(plan["trial"] == digest(trial), "different trial")
    evidence = {}

    def check(item, phase):
        key = item["tree"]
        data = (folder / (key + ".patch")).read_bytes()
        require(digest(data) == item["patch"], "changed nomination")
        tag = phase + "-" + key
        path = folder / (tag + ".json")
        names = control["target_names" if phase == "probe" else "full_names"]
        if not path.exists():
            with checkout(case) as repo:
                require(digest(get_tree(repo, case)) == trial["base"], "changed base")
                apply_bytes(repo, data)
                require(digest(get_tree(repo, case)) == key, "Git application")
                start = time.monotonic()
                before = resource.getrusage(resource.RUSAGE_CHILDREN)
                try:
                    raw = invoke(case, repo, {"names": names, "modules": CONFIG[case]["modules"]})
                except subprocess.TimeoutExpired as exc:
                    after = resource.getrusage(resource.RUSAGE_CHILDREN)
                    raw = {
                        "error": "timeout",
                        "timeout": exc.timeout,
                        "seconds": time.monotonic() - start,
                        "cpu": after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime,
                    }
                require(digest(get_tree(repo, case)) == key, "mutated source")
            atomic(path, {"tree": key, "phase": phase, "raw": raw})
        saved = read(path)
        require(saved["tree"] == key and saved["phase"] == phase, "identity mismatch")
        raw = saved["raw"]
        tests = control["public" if phase == "probe" else "full"]
        skipped = (
            [] if phase == "probe" else control["evidence"]["gate-" + trial["base"]]["skipped"]
        )
        observed = raw.get("passed")
        if raw.get("error") or raw.get("skipped", []) != skipped or sorted(observed or {}) != tests:
            observed = None
        row = {
            "passed": observed,
            "seconds": raw["seconds"],
            "cpu": raw["cpu"],
            "digest": digest(raw),
        }
        if "timeout" in raw:
            row["timeout"] = raw["timeout"]
        evidence[tag] = row
        print(case, tag[:14], sum(observed.values()) if observed else None, len(tests), flush=True)
        return bool(observed and all(observed.values()))

    choices = {}
    for method, options in plan["options"].items():
        trace = []
        for item in options:
            trace.append(item["tree"])
            if check(item, "probe"):
                choices[method] = {"trace": trace, "answer": item}
                break
        else:
            choices[method] = {"trace": trace, "answer": None}
    file = folder / "choices.json"
    if not file.exists():
        atomic(file, choices)
    require(read(file) == choices, "public decisions changed")
    original = [trial["evidence"]["gate-" + k] for k in [trial["base"], *trial["inputs"]]]
    failed = all(r["passed"] and not all(r["passed"].values()) for r in original)
    for row in choices.values():
        item = row["answer"]
        row["accepted"] = bool(item and check(item, "gate") and check(item, "repeat"))
        row["novel"] = bool(row["accepted"] and failed)
        row["probes"] = charges([evidence["probe-" + k] for k in row["trace"]])
        row["grades"] = charges(
            original
            + [
                evidence[phase + "-" + item["tree"]]
                for phase in ("gate", "repeat")
                if item and phase + "-" + item["tree"] in evidence
            ]
        )
    return {
        "status": "scored",
        "plan": plan,
        "methods": choices,
        "evidence": evidence,
        "all_failed": failed,
        "recovery_model_calls": 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["prepare", "run", "evidence"])
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    cases = args.cases or ORDER
    TASKS.update(CONFIG)
    if set(cases) - CONFIG.keys():
        parser.error("unknown case")
    if args.stage == "evidence":
        save(OUT / "summary.jsonl", [read(OUT / c / "result.json") for c in ORDER], lines=True)
        return
    for case in cases:
        folder = OUT / case
        folder.mkdir(parents=True, exist_ok=True)
        history = ROOT / "study" / case
        control = read(history / "calibration.json")
        dest = folder / "result.json"
        if control["status"] != "ready":
            atomic(dest, {"status": "unscored", "case": case, "control": digest(control)})
            print(case, "unscored")
            continue
        trial = read(history / "results.json")
        require(trial["prior"] == digest(control), "control drift")
        file = folder / "plan.json"
        if args.stage == "prepare" and not file.exists():
            atomic(file, nominate(case, folder, trial, control))
        proposal = read(file)
        require(digest(trial) == proposal["trial"], "trial changed")
        print(
            case,
            proposal.get("skip"),
            {k: len(v) for k, v in proposal["options"].items()},
            flush=True,
        )
        if args.stage == "run":
            data = execute(case, folder, control, trial, proposal)
            if dest.exists():
                require(read(dest) == data, "changed result")
            atomic(dest, data)


if __name__ == "__main__":
    main()
