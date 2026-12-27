"""Separate original decisions from post hoc simplifications and verify each new outcome."""

from __future__ import annotations

import argparse
import time

from mosaic.branches import choices
from mosaic.workspace import digest

from .analogy_study import execute
from .evidence import read, require, save
from .lazy import materialize
from .partial import CONFIG, ORDER, ROOT, TASKS
from .sources import DATA, apply
from .study import atomic, patch

OUT = DATA / "branch-study"


def prepare(case, trial, folder):
    t = time.monotonic()
    space = materialize(case, CONFIG[case], trial, ROOT, ROOT / (case + ".patch"))
    base = space.base
    options = choices(space)
    proposal = {"case": case, "trial": digest(trial), "eligible": len(options), "options": {}}
    for name in ("localized", "static"):
        localized = name == "localized"
        seen = {trial["base"], *trial["inputs"]}
        entries = proposal["options"][name] = []
        for item in sorted(options, key=lambda opt, using=localized: opt.rank(using)):
            if localized and len(item.support) < 2:
                continue
            tree = item.apply(base)
            if not tree or digest(tree) in seen:
                continue
            key = digest(tree)
            seen.add(key)
            data = patch(base, tree)
            dest = folder / (key + ".patch")
            if not dest.exists():
                dest.write_bytes(data)
            require(
                dest.read_bytes() == data and apply(base, data.decode()) == tree, "changed patch"
            )
            decision = {
                "path": item.path,
                "line": item.before.lineno,
                "retain": item.keep,
                "indexed": item.uses,
                "support": [trial["inputs"][i] for i in item.support],
            }
            entries.append({"tree": key, "patch": digest(data), "decision": decision})
            if len(entries) == 4:
                break
    proposal["prepare_s"] = time.monotonic() - t
    return proposal


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("prepare", "run", "evidence"))
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    TASKS.update(CONFIG)
    if args.stage == "evidence":
        save(OUT / "summary.jsonl", [read(OUT / c / "result.json") for c in ORDER], lines=True)
        return
    for case in args.cases or ORDER:
        require(case in CONFIG, "unknown case")
        history = ROOT / "study" / case
        ctrl = read(history / "calibration.json")
        folder = OUT / case
        folder.mkdir(exist_ok=True, parents=True)
        result = folder / "result.json"
        if ctrl["status"] != "ready":
            if not result.exists():
                atomic(result, {"case": case, "status": "unscored", "control": digest(ctrl)})
            continue
        trial = read(history / "results.json")
        require(digest(ctrl) == trial["prior"], "control drift")
        manifest = folder / "plan.json"
        if not manifest.exists() and args.stage == "prepare":
            atomic(manifest, prepare(case, trial, folder))
        plan = read(manifest)
        require(plan["trial"] == digest(trial), "input drift")
        print(case, plan["eligible"], {k: len(v) for k, v in plan["options"].items()}, flush=True)
        if args.stage == "run":
            outcome = execute(case, folder, ctrl, trial, plan)
            if result.exists():
                require(read(result) == outcome, "changed outcome")
            else:
                atomic(result, outcome)


if __name__ == "__main__":
    main()
