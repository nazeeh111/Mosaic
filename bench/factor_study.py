"""Measure every whole-file combination in three frozen pools. Review before executing."""

from __future__ import annotations

import argparse
import itertools
import os
import subprocess
from pathlib import Path

from .evidence import ROOT, read, require, sha
from .fresh_search import run_candidate
from .native import checkout, python, run
from .probes import NAMES
from .promotion_search import pinned
from .relation_study import spent, timer
from .sources import CASES
from .study import atomic, patch
from .verify_fresh import RESULTS, read_gz, write
from .visitor_study import inputs

SHAPES = {"14315": (7, 8), "19783": (6, 7), "14248": (10, 6, 6)}
GROUPS = {"14315": (0, 0, 0, 1, 1), "19783": (1, 0, 0, 0), "14248": (0, 0, 1, 1, 2, 2, 0)}
PUBLIC = RESULTS / "factors.json.gz"


def setup(case, review, prepare):
    record, base, trees = inputs(case)
    columns = {}
    if prepare:
        review.mkdir(parents=True, exist_ok=True)
    for j, path in enumerate(CASES[case]):
        versions = list(dict.fromkeys([base[path]] + [trees[k][path] for k in sorted(trees)]))
        columns[path] = versions
        for i, source in enumerate(versions[1:], start=1):
            diff = patch({path: base[path]}, {path: source})
            dest = review / f"{j}-{i}.patch"
            if prepare and not dest.exists():
                with dest.open("xb") as f:
                    f.write(diff)
            require(dest.read_bytes() == diff, "review required")
    require(tuple(map(len, columns.values())) == SHAPES[case], "changed domains")
    coords = {
        k: [values.index(t[p]) for p, values in columns.items()] for k, t in sorted(trees.items())
    }
    executable = python(case)
    version = subprocess.check_output(
        [executable, "-IB", "-c", "import sys;print(sys.version.split()[0])"],
        text=True,
        env={"PATH": os.defpath},
    ).strip()
    info = {
        "case": case,
        "base": sha(base),
        "inputs": coords,
        "record": sha(record),
        "paths": list(columns),
        "names": NAMES[case],
        "groups": list(GROUPS[case]),
        "columns": [[sha(v.encode()) for v in values] for values in columns.values()],
        "python": version,
        "drivers": {
            name: sha((ROOT / name).read_bytes())
            for name in ("probes.py", "factor_study.py", "native.py", "fresh_search.py")
        },
    }
    return base, columns, info


def grid(info):
    axes = [range(len(col)) for col in info["columns"]]
    points = list(itertools.product(*axes))
    first = [tuple(v) for v in info["inputs"].values()]
    return list(
        dict.fromkeys([points[0], *first, *sorted(points, key=lambda t: sum(x != 0 for x in t))])
    )


def combine(columns, point):
    return {p: values[i] for (p, values), i in zip(columns.items(), point, strict=True)}


def scrub(result):
    public = {k: v for k, v in result.items() if k not in ("tail", "error", "errors")}
    if result.get("error"):
        public["error"] = "timeout" if result["error"] == "timeout" else "checker"
    if "errors" in result:
        errors = result["errors"]
        if isinstance(errors, dict):
            public["errors"] = {name: value.split(":", 1)[0] for name, value in errors.items()}
        else:
            public["errors"] = errors
    return public


def task(folder, case, stage):
    begin = timer()
    prepare = stage == "prepare"
    out = folder / case
    base, columns, info = setup(case, out / "review", prepare)
    pinned(out / "pin.json", info)
    if prepare:
        target = out / "acquisition.json"
        if not target.exists():
            atomic(target, spent(begin))
        print(case, len(info["inputs"]), SHAPES[case], "review", out / "review", flush=True)
        return
    if stage == "grade":
        grade(out, base, columns, info)
        return
    with checkout(case, tests=False) as root:
        path = out / "setup.json"
        if not path.exists():
            atomic(path, spent(begin))
        for i, point in enumerate(grid(info)):
            file = out / f"public-{i:03}.json"
            tree = combine(columns, point)
            if not file.exists():
                start = timer()
                row = run_candidate(root, base, tree, lambda: run(case, root, "probe"))
                atomic(file, {**row, "point": list(point), "charge": spent(start)})
            row = read(file)
            require(
                row["point"] == list(point)
                and row["tree"] == sha(tree)
                and row["patch"] == sha(patch(base, tree)),
                "drift",
            )
            print(case, i, point, row.get("bits"), round(row["charge"]["seconds"], 2), flush=True)


def grade(out, base, columns, info):
    case = info["case"]
    published = read_gz(PUBLIC)
    require(published[case]["pin"] == info, "public identity changed")
    target = (1 << len(info["names"])) - 1
    for row in published[case]["rows"]:
        if row.get("bits") != target:
            continue
        tree = combine(columns, row["point"])
        require(sha(tree) == row["tree"], "different nominee")
        for trial in range(2):
            path = out / f"grade-{row['tree']}-{trial}.json"
            if not path.exists():
                start = timer()
                with checkout(case, tests=True) as root:
                    result = run_candidate(root, base, tree, lambda: run(case, root, "oracle"))
                atomic(path, {**result, "charge": spent(start)})
            result = read(path)
            require(
                result["patch"] == row["patch"] and result["tree"] == row["tree"], "different patch"
            )
            print(case, row["tree"][:12], trial, result.get("passed"), flush=True)
            if not result.get("passed"):
                break


def pack(folder):
    result = {}
    for case in SHAPES:
        out = folder / case
        info = read(out / "pin.json")
        rows = [scrub(read(f)) for f in sorted(out.glob("public-*.json"))]
        require([r["point"] for r in rows] == [list(v) for v in grid(info)], "missing measurement")
        result[case] = {
            "pin": info,
            "rows": rows,
            "acquisition": read(out / "acquisition.json"),
            "setup": read(out / "setup.json"),
        }
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=["prepare", "measure", "pack", "grade"])
    p.add_argument("folder", type=Path)
    p.add_argument("--case", choices=SHAPES)
    a = p.parse_args()
    if a.stage == "pack":
        write(a.folder / PUBLIC.name, pack(a.folder))
    else:
        for case in [a.case] if a.case else SHAPES:
            task(a.folder.resolve(), case, a.stage)


if __name__ == "__main__":
    main()
