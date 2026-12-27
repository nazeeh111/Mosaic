"""Replay the captured Django 13406 terminal state with only three public checks."""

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

CASE = "13406"
TASK = CONFIG[CASE]


def prepare(folder, repo):
    folder.mkdir(parents=True, exist_ok=True)
    revision = TASK["base"]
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
    submitted, _, labels = fetch(CASE)
    pin(folder / "agent.patch", submitted)
    changes = []
    for item in read(DATA / "upstream" / (CASE + ".files")):
        name = item["filename"]
        if name in TASK["tests"]:
            changes.append(f"--- a/{name}\n+++ b/{name}\n" + item["patch"] + "\n")
    require(len(changes) == len(TASK["tests"]), "test patch missing")
    tests = folder / "tests.patch"
    pin(tests, "".join(changes).encode())
    source = read(DEFAULT)
    check(source)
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
            "modules": TASK["modules"],
            "names": targets,
            "ids": source["tests"]["full" if full else "public"],
        }
        if full:
            config["names"] = targets + sorted(labels["PASS_TO_PASS"]["success"])
            config["controls"] = controls
        path = folder / (stage + "-tests.json")
        pin(path, canonical(config).encode())
        argv = [python(CASE), "-IB", HERE / "query_contract.py", path, tests, DATA / "deps"]
        files = ["partial_driver.py", "partition_driver.py", "deps.json"]
        if full:
            files.extend(["check_projection.py", "query_grid.py"])
        fingerprint = [digest((HERE / name).read_bytes()) for name in files]
        fingerprint.append(digest((HERE.parent / "mosaic/unittest_probe.py").read_bytes()))
        specs[stage] = {
            "version": 1,
            "goal": "Restore queryset projections after serializing a query.",
            "paths": TASK["paths"],
            "support": [
                "django",
                "tests/runtests.py",
                "tests/test_sqlite.py",
                "tests/urls.py",
                "tests/queryset_pickle",
            ],
            "probe": {
                "argv": list(map(str, argv)),
                "names": config["ids"] + (["projection", "controls"] if full else []),
            },
            "timeout": 1500,
            "epoch": digest(fingerprint),
        }
        pin(folder / (stage + ".json"), canonical(specs[stage]).encode())
    return specs, source


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["fetch", "run"])
    parser.add_argument("--root", type=Path, default=DATA / "query-recovery")
    parser.add_argument("--repo", type=Path)
    args = parser.parse_args()
    folder = args.root.resolve()
    repo = args.repo.resolve() if args.repo else folder / "django"
    if args.stage == "run" and not (folder / "agent.patch").is_file():
        parser.error("fetch and inspect the inputs first")
    specs, source = prepare(folder, repo)
    trace = ROOT / (CASE + ".trace")
    if args.stage == "fetch":
        print(folder / "agent.patch", trace, folder / "tests.patch", sep="\n")
        return
    known = {
        "base": source["runs"]["base"]["tree"],
        "submitted": source["runs"]["terminal"]["tree"],
    }
    run(folder, repo, specs, task=TASK, trace=trace, known=known, arm="assignment")
    receipt = read(folder / "summary.json")
    require(
        receipt["answer"] == source["selection"]["tree"]
        and receipt["patch"] == source["selection"]["patch"],
        "different recovered implementation",
    )


if __name__ == "__main__":
    main()
