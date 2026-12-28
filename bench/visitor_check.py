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


def measure(folder, stage):
    script = HERE / ("visitor_" + stage + ".py")
    for label, (delta, tree) in versions(folder).items():
        name = folder / (stage + "-" + label + ".json")
        identifier = {"script": digest(script.read_bytes()), "patch": digest(delta)}
        if not name.exists():
            with checkout(CASE, tests=stage == "modules") as root:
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
        if stage == "grid":
            result = {k: len(v) for k, v in score(values).items()}
        else:
            result = {k: sum(v == k for v in values.values()) for k in set(values.values())}
        print(stage, label, len(values), result, round(data["seconds"], 2), flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=["grid", "modules"])
    p.add_argument("--out", type=Path, default=DATA / "visitor" / "trial")
    args = p.parse_args()
    measure(args.out, args.stage)


if __name__ == "__main__":
    main()
