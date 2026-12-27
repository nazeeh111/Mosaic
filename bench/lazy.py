"""Replay saved public coverage on identical inputs and compare the complete proposal streams."""

from __future__ import annotations

import argparse
import importlib.util
import subprocess
import tarfile
import tempfile
import time
from copy import deepcopy
from pathlib import Path

from mosaic.edits import Space
from mosaic.influence import on_demand
from mosaic.workspace import digest

from .evidence import read, require, save
from .sources import DATA, HOME, apply

REFERENCE = "eed8265d8c434ff0380a86c410bda439fb256db0"
REFERENCE_HASH = "dee6789e6cae2d1383fac6757ed84658a75322951ec82c0448e40f57d3a3d8eb"
HERE = Path(__file__).resolve().parent


def previous():
    """Use the reviewed implementation from Git, independent of the new ranking code."""
    source = subprocess.check_output(["git", "show", REFERENCE + ":mosaic/influence.py"], cwd=HOME)
    require(digest(source) == REFERENCE_HASH, "different reference code")
    with tempfile.TemporaryDirectory(prefix="mosaic-reference-") as folder:
        path = Path(folder) / "eager.py"
        path.write_bytes(source)
        spec = importlib.util.spec_from_file_location("eager", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    return module.proposals


def materialize(case, config, result, root, terminal):
    # Extract just the pinned editable source bytes. Run no submitted code.
    path = DATA / "upstream" / f"{case}.tar.gz"
    require(digest(path.read_bytes()) == config["archive"], "archive changed")
    base = {}
    with tarfile.open(path) as tar:
        for part in tar:
            name = part.name.partition("/")[2]
            if part.isfile() and name in config["paths"]:
                base[name] = tar.extractfile(part).read().decode()
    require(digest(base) == result["base"], "different base")
    versions = {}
    patches = [(terminal, config["patch"], result["submitted"])]
    for name, item in result["eligibility"].items():
        if "tree" in item:
            patches.append((root / "review" / case / f"{name}.patch", item["sha256"], item["tree"]))
    for file, sha, key in patches:
        raw = file.read_bytes()
        require(digest(raw) == sha, "input patch changed")
        tree = apply(base, raw.decode())
        require(digest(tree) == key, "different Git application")
        versions[key] = tree
    require(list(versions) == result["inputs"], "tree order changed")
    return Space(base, list(versions.values()))


def comparison(case, config, reference, *, partial=False):
    root = DATA / ("partial" if partial else "influence")
    folder = (root / "study" if partial else root) / case
    if partial:
        control = read(folder / "calibration.json")
        if control["status"] != "ready":
            return {"case": case, "status": "unscored", "control": digest(control)}
    result = read(folder / "results.json")
    run = result["pool"]["transfer"]
    info = {"case": case, "trial": digest(result), "original": len(run["profiled"])}
    if run["answer"] in result["inputs"]:
        require(not run["profiled"] and not run["attempts"], "unexpected selection")
        return dict(info, status="selected")
    terminal = DATA / ("partial" if partial else "regression-states/verified") / f"{case}.patch"
    space = materialize(case, config, result, root, terminal)
    keys = dict(zip([0, *space.originals], [result["base"], *result["inputs"]], strict=True))
    rows, profiles, costs = {}, {}, {}
    for mask, key in keys.items():
        probe = result["evidence"]["probe-" + key]["passed"]
        if probe is None:
            continue
        rows[mask] = sum(1 << i for i, n in enumerate(sorted(probe)) if probe[n])
        tag = "profile-" + key
        raw = read(folder / (tag + ".json"))
        published = result["evidence"][tag]
        require(raw["tree"] == key and raw["passed"] == published["passed"], "wrong profile")
        if raw["passed"] is not None:
            require(
                raw["passed"] == probe and digest(raw["profile"]) == published["profile_hash"],
                "profile drift",
            )
        profiles[mask] = raw.get("profile")
        costs[mask] = {k: published[k] for k in ("cpu", "seconds")}
    order = sorted(rows, key=lambda m: (-rows[m].bit_count(), m))[:32]
    needed = [m for m in order if any(rows[m] & ~rows[n] and rows[n] & ~rows[m] for n in order)]
    original = deepcopy(space)
    before = time.process_time()
    expected = list(
        reference(original, rows, {m: profiles[m] for m in needed if profiles[m] is not None})
    )
    eager_cpu = time.process_time() - before
    paid = []

    def observe(m):
        require(m in needed and m not in paid, "unnecessary or duplicate profile")
        paid.append(m)
        return profiles[m]

    def cost(masks):
        return {
            "versions": [keys[m] for m in masks],
            **{k: sum(costs[m][k] for m in masks) for k in ("cpu", "seconds")},
        }

    start = time.process_time()
    actual = []
    for pair in on_demand(space, rows, order, observe):
        actual.append((pair, len(paid), time.process_time() - start))
    full_cpu = time.process_time() - start
    require(expected == [row[0] for row in actual], "proposal or attribution drift")
    seen = set(keys.values())
    distinct = []
    for (mask, decision), calls, cpu in actual:
        key = digest(space.render(mask))
        if key not in seen:
            distinct.append((key, decision, calls, cpu))
            seen.add(key)
    stop = run["attempts"]
    require(run["trace"][len(keys) :] == [r[0] for r in distinct[:stop]], "historical proposals")
    require(run["decisions"] == [r[1] for r in distinct[:stop]], "historical provenance")
    if not run["answer"] and stop < (8 if partial else 12):
        require(stop == len(distinct), "missing abstention")

    def prefix(n):
        if n and n <= len(distinct):
            _, _, count, cpu = distinct[n - 1]
            return dict(cost(paid[:count]), planner_cpu=cpu)
        return dict(cost(paid), planner_cpu=full_cpu)

    return dict(
        info,
        status="compared",
        stream=digest(expected),
        proposals=len(expected),
        distinct=len(distinct),
        eager=dict(cost(needed), planner_cpu=eager_cpu),
        first=prefix(1),
        stop=prefix(stop if run["answer"] or stop == (8 if partial else 12) else 0),
        full=prefix(0),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--partial", action="store_true")
    args = parser.parse_args()
    source = "partial" if args.partial else "partition"
    tasks = read(HERE / f"{source}-input.json")
    reference = previous()
    report = {
        "reference": REFERENCE,
        "implementation": digest((HOME / "mosaic/influence.py").read_bytes()),
        "rows": [],
    }
    for case in sorted(tasks) if args.partial else ["16560", "11885", "16950"]:
        row = comparison(case, tasks[case], reference, partial=args.partial)
        print(
            case,
            row["status"],
            row.get("proposals"),
            [len(row[m]["versions"]) for m in ("eager", "first", "stop", "full") if m in row],
            flush=True,
        )
        report["rows"].append(row)
    save(DATA / "lazy" / f"{source}.json", report)


if __name__ == "__main__":
    main()
