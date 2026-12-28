"""Independent semantic and regression checks after the visitor proposals are fixed."""

from __future__ import annotations

import argparse
from pathlib import Path

from mosaic.workspace import digest

from .challenge import execute
from .evidence import read, require
from .native import HERE, apply_bytes, checkout, upstream_diff
from .native import read as sources
from .sources import DATA
from .study import atomic, patch
from .visitor_grid import score
from .visitor_study import CASE, inputs
from .visitor_wide import score as wide_score


def versions(folder):
    initial = read(folder / "plan.json")
    retry = read(folder / "retry.json")
    record, base, pool = inputs(CASE)
    require(
        initial["original"] == digest(record) and retry["initial"] == digest(initial),
        "study identity",
    )
    require(read(folder / "retry-selection.json")["plan"] == digest(retry), "unsealed selection")
    versions = {"base": (b"", digest(base))}
    for k in sorted({p["owner"] for p in initial["parts"]}):
        versions["donor-" + k[:8]] = (patch(base, pool[k]), k)
    for name, plan in (("joint", initial), ("revised", retry)):
        item = plan["proposals"][name]
        delta = (folder / (item["tree"] + ".patch")).read_bytes()
        require(digest(delta) == item["patch"], "patch mismatch")
        versions[name] = (delta, item["tree"])
    versions["reference"] = (upstream_diff(CASE, False), None)
    versions["revised-repeat"] = versions["revised"]
    versions["reference-repeat"] = versions["reference"]
    return versions


def extended(folder, stage):
    available = versions(folder)
    plan = read(folder / "final-plan.json")
    require(digest(plan) == read(folder / "final-selection.json")["plan"], "unsealed final plan")
    for label, item in plan["proposals"].items():
        if label != "combined" and stage != "grid":
            continue
        delta = (folder / (item["tree"] + ".patch")).read_bytes()
        require(digest(delta) == item["patch"], "wrong final tree")
        available[label] = (delta, item["tree"])
    available["combined-repeat"] = available["combined"]
    if stage in ("wide", "compat"):
        return {
            k: v
            for k, v in available.items()
            if k
            in ("base", "reference", "reference-repeat", "revised", "combined", "combined-repeat")
        }
    return available


def measure(folder, stage, finish=False):
    script = HERE / ("visitor_" + stage + ".py")
    inventory = extended(folder, stage) if finish else versions(folder)
    for label, (delta, tree) in inventory.items():
        name = folder / (stage + "-" + label + ".json")
        identifier = {"script": digest(script.read_bytes()), "patch": digest(delta)}
        if not name.exists():
            with checkout(CASE, tests=stage in ("modules", "compat")) as root:
                if delta:
                    apply_bytes(root, delta)
                before = digest(sources(root, CASE))
                require(not tree or before == tree, "different checkout")
                raw, timing = execute(CASE, root, script)
                require(digest(sources(root, CASE)) == before, "modified source")
            atomic(name, {"identity": identifier, "tree": before, "values": raw, **timing})
        data = read(name)
        require(
            data["identity"] == identifier and (not tree or tree == data["tree"]),
            "different measurement",
        )
        values = data["values"]
        if stage in ("grid", "wide"):
            evaluate = score if stage == "grid" else wide_score
            result = {k: len(v) for k, v in evaluate(values).items()}
        else:
            result = {k: sum(v == k for v in values.values()) for k in set(values.values())}
        print(stage, label, len(values), result, round(data["seconds"], 2), flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=["grid", "modules", "wide", "compat"])
    p.add_argument("--out", type=Path, default=DATA / "visitor" / "trial")
    p.add_argument("--finish", action="store_true", help="include the post-selection trials")
    args = p.parse_args()
    measure(args.out, args.stage, args.finish or args.stage in ("wide", "compat"))


if __name__ == "__main__":
    main()
