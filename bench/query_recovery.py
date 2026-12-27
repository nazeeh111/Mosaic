"""Replay Django query repairs from captured submissions and public tests."""

from __future__ import annotations

import argparse
from pathlib import Path

from mosaic.workspace import canonical, digest, git, resolve

from .check_projection import DEFAULT, check
from .evidence import read, require
from .live_repair import pin, run
from .native import python
from .partial import CONFIG, ROOT, fetch
from .partition_study import HERE
from .sources import DATA
from .verify_transfer import rows


def prepare(folder, repo, case="13406"):
    task = CONFIG[case]
    folder.mkdir(parents=True, exist_ok=True)
    revision = task["base"]
    if not repo.exists():
        repo.mkdir()
        git(repo, "init", "-q", "-b", "local")
        git(
            repo,
            "fetch",
            "--depth=1",
            "--no-tags",
            "https://github.com/django/django.git",
            revision,
        )
    require(resolve(repo, revision) == revision, "wrong Django commit")
    submitted, _, labels = fetch(case)
    pin(folder / "agent.patch", submitted)
    changes = []
    for item in read(DATA / "upstream" / (case + ".files")):
        name = item["filename"]
        if name in task["tests"]:
            changes.append(f"--- a/{name}\n+++ b/{name}\n" + item["patch"] + "\n")
    require(len(changes) == len(task["tests"]), "test patch missing")
    tests = folder / "tests.patch"
    pin(tests, "".join(changes).encode())
    if case == "14140":
        source = next(row for row in rows(HERE / "results/partial.jsonl") if row["case"] == case)
        ids = source
        controls = None
    else:
        source = read(DEFAULT)
        check(source)
        ids = source["tests"]
        original = source["runs"]["base"]
        controls = digest(
            {
                k: source["values"][i]
                for k, i in zip(source["keys"], original["indices"], strict=True)
                if not k.endswith("/query")
            }
        )
    targets = sorted(labels["FAIL_TO_PASS"]["failure"] + labels["FAIL_TO_PASS"]["success"])
    specs = {}
    for stage in ("public", "gate"):
        full = stage == "gate"
        config = {
            "modules": task["modules"],
            "names": targets,
            "ids": ids["full" if full else "public"],
        }
        if full:
            config["names"] = targets + sorted(labels["PASS_TO_PASS"]["success"])
            if controls:
                config["controls"] = controls
        path = folder / (stage + "-tests.json")
        pin(path, canonical(config).encode())
        argv = [python(case), "-IB", HERE / "query_contract.py", path, tests, DATA / "deps"]
        files = ["partial_driver.py", "partition_driver.py", "deps.json"]
        if full and controls:
            files.extend(["check_projection.py", "query_grid.py"])
        fingerprint = [digest((HERE / name).read_bytes()) for name in files]
        fingerprint.append(digest((HERE.parent / "mosaic/unittest_probe.py").read_bytes()))
        specs[stage] = {
            "version": 1,
            "goal": (
                "Restore queryset projections after serializing a query."
                if controls
                else "Preserve the meaning of Boolean query conditions during reconstruction."
            ),
            "paths": task["paths"],
            "support": [
                "django",
                "tests/runtests.py",
                "tests/test_sqlite.py",
                "tests/urls.py",
                *sorted({"tests/" + m.split(".")[0] for m in task["modules"]}),
            ],
            "probe": {
                "argv": list(map(str, argv)),
                "names": config["ids"] + (["projection", "controls"] if full and controls else []),
            },
            "timeout": 1500,
            "epoch": digest(fingerprint),
        }
        if full and case == "14140":
            additional = {}
            for name, filename in (("conditions", "conditions"), ("nested", "conditions-nested")):
                data = read(HERE / f"results/{filename}.json")
                expected = folder / (name + "-direct.json")
                pin(expected, canonical({key: data[key] for key in ("direct", "methods")}).encode())
                cmd = [
                    python(case),
                    "-IB",
                    HERE / "filter_gate.py",
                    HERE / ("query_" + name + ".py"),
                    DATA / "deps",
                    expected,
                ]
                additional[name] = list(map(str, cmd))
            specs[stage]["checks"] = additional
        pin(folder / (stage + ".json"), canonical(specs[stage]).encode())
    return specs, source


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["fetch", "run"])
    parser.add_argument("--root", type=Path)
    parser.add_argument("--case", choices=("13406", "14140"), default="13406")
    parser.add_argument("--repo", type=Path)
    args = parser.parse_args()
    case = args.case
    folder = (
        args.root or DATA / ("query-recovery" if case == "13406" else "filter-recovery")
    ).resolve()
    repo = args.repo.resolve() if args.repo else folder / "django"
    if args.stage == "run" and not (folder / "agent.patch").is_file():
        parser.error("fetch and inspect the inputs first")
    specs, source = prepare(folder, repo, case)
    trace = ROOT / (case + ".trace")
    older = []
    if case == "14140":
        known = source["result"]
        for name, entry in known["eligibility"].items():
            if "tree" in entry:
                patch = ROOT / "review" / case / (name + ".patch")
                if not patch.is_file():
                    raise ValueError(
                        "prepare the archive first with python3 -B -m bench.partial fetch 14140"
                    )
                require(digest(patch.read_bytes()) == entry["sha256"], "older input changed")
                older.append((name, patch, entry["tree"]))
    if args.stage == "fetch":
        print(
            folder / "agent.patch", trace, folder / "tests.patch", *(r[1] for r in older), sep="\n"
        )
        return
    if not older:
        known = {
            "base": source["runs"]["base"]["tree"],
            "submitted": source["runs"]["terminal"]["tree"],
        }
    run(
        folder,
        repo,
        specs,
        task=CONFIG[case],
        trace=trace,
        known=known,
        arm="simplify" if older else "assignment",
        older=older,
    )
    receipt = read(folder / "summary.json")
    if older:
        expected = read(HERE / "results/conditions-repaired.json")["runs"]["revised"]
        require(
            receipt["answer"] == expected["tree"]
            and receipt["patch"] == expected["identity"]["delta"],
            "different branch repair",
        )
        return
    require(
        receipt["answer"] == source["selection"]["tree"]
        and receipt["patch"] == source["selection"]["patch"],
        "different recovered implementation",
    )


if __name__ == "__main__":
    main()
