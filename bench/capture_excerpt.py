"""Reproduce the extraction and public search for SymPy 19495."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

from mosaic.workspace import git

from .evidence import read, require, sha
from .fragment_screen import elapsed, now
from .sources import DATA, source
from .study import atomic
from .traces import PUBLIC

HERE = Path(__file__).resolve().parent
REV = "25fbcce5b1a4c7e3956e6062930f4a44ce95a632"
TAR = "c2d68e442c66575e132b943979cf9a80bfbefd06051c0ff7a4708763b96a69e3"
SOURCE = "3b942f9441e606df1024aca875272c7b751d8f3a318d11384b42bb1964b8ab43"
PATH = "sympy/sets/conditionset.py"
ID = "sympy__sympy-19495"
TRACE = read(HERE / "screen.json")["traces"][ID]["trace"]
NAMES = ["image", "outside", "positive", "pending"]


def prepare(root, python):
    root.mkdir(parents=True, exist_ok=True)
    repo = root / "repo"
    require(not repo.exists(), "use a fresh project")
    m = read(HERE / "deps.json")["mpmath"]
    archives = {
        "sympy": (
            root / "source.tar.gz",
            TAR,
            f"https://codeload.github.com/sympy/sympy/tar.gz/{REV}",
        ),
        "mpmath": (
            DATA / "pkgs/mpmath.tar.gz",
            m["sha256"],
            f"https://codeload.github.com/{m['repo']}/tar.gz/refs/tags/{m['tag']}",
        ),
    }
    source(f"{PUBLIC}/trajs/{ID}.traj.json", TRACE, DATA / "new/19495.traj.json")
    for file, checksum, url in archives.values():
        source(url, checksum, file)
    start = now()
    deps = root / "pinned.zip"
    with zipfile.ZipFile(deps, "x", compression=zipfile.ZIP_DEFLATED) as out:
        for package, (path, _, _) in archives.items():
            with tarfile.open(path) as tar:
                for mem in sorted(tar, key=lambda t: t.name):
                    rel = Path(*Path(mem.name).parts[1:])
                    if (
                        not mem.isfile()
                        or rel.suffix != ".py"
                        or not rel.is_relative_to(package)
                        or ".." in rel.parts
                        or "tests" in rel.parts
                    ):
                        continue
                    raw = tar.extractfile(mem).read()
                    if str(rel) == PATH:
                        require(sha(raw) == SOURCE, "base changed")
                        (repo / rel).parent.mkdir(parents=True)
                        (repo / rel).write_bytes(raw)
                    else:
                        out.writestr(
                            zipfile.ZipInfo(str(rel)), raw, compress_type=zipfile.ZIP_DEFLATED
                        )
    for name in ["load_version.py", "substitution.py"]:
        shutil.copyfile(HERE / "fixtures" / name, repo / name)
    git(repo, "init", "-q", "-b", "main")
    git(repo, "add", "--", PATH, "load_version.py", "substitution.py")
    git(repo, "-c", "user.name=Example", "-c", "user.email=example@localhost", "commit", "-qm", ID)
    task = {
        "version": 1,
        "paths": [PATH],
        "goal": "Substitute a free parameter into a ConditionSet without rebinding its variable.",
        "timeout": 300,
        "probe": {
            "argv": [
                str(python),
                "-I",
                "-S",
                "-B",
                "load_version.py",
                str(deps),
                "substitution.py",
            ],
            "names": NAMES,
        },
    }
    atomic(root / "public.json", task)
    atomic(
        root / "setup.json",
        {
            "base": SOURCE,
            "archive": TAR,
            "trace": TRACE,
            "dependencies": sha(deps.read_bytes()),
            "cost": elapsed(start),
        },
    )
    print("Review", repo, "and pinned sources before running the probe.", flush=True)


def cli(state, key, *args, allowed=(0,)):
    out = state.parent / (key + ".json")
    require(not out.exists(), "completed command exists")
    before = now()
    p = subprocess.run(
        [sys.executable, "-B", "-m", "mosaic", "--state", state, *map(str, args)],
        capture_output=True,
        check=False,
    )
    timing = elapsed(before)
    if p.returncode not in allowed:
        (state.parent / (key + ".err")).write_bytes(p.stderr + p.stdout)
        raise ValueError(f"{key} exit {p.returncode}: {p.stderr[-260:]!r}")
    result = json.loads(p.stdout)
    atomic(out, {"cost": timing, "data": result})
    return result


def search(root, name):
    repo = root / "repo"
    trial = root / name
    trial.mkdir()
    state = trial / "state"
    require(
        sha((root / "pinned.zip").read_bytes()) == read(root / "setup.json")["dependencies"],
        "dependency drift",
    )
    require(
        sha((repo / PATH).read_bytes()) == SOURCE and not git(repo, "status", "--porcelain"),
        "different project",
    )
    init = cli(state, "init", "init", root / "public.json", "--repo", repo)
    trace = DATA / "new/19495.traj.json"
    require(sha(trace.read_bytes()) == TRACE, "changed trajectory")
    capture = cli(
        state,
        "capture",
        "ingest",
        "archive",
        trace,
        *(["--excerpts"] if name == "excerpt" else []),
    )
    require(
        capture["accepted"] == 2
        and not capture["rejected"]
        and capture.get("excerpts", 0) == int(name == "excerpt"),
        "unexpected capture",
    )
    result = cli(
        state,
        "recover",
        "recover",
        "--budget",
        "8",
        "--seed",
        "378",
        "--no-reduce",
        allowed=(0, 1),
    )
    folder = Path(result["directory"])
    report = read(folder / "report.json")
    audit = cli(state, "audit", "audit", folder / "report.json")
    require(audit["decision_replay"] and init["task"] == report["task"], "decision drift")
    if report["winner"] is None:
        cli(state, "reproduce", "reproduce", folder / "next.json")
    require(not git(repo, "status", "--porcelain"), "checkout changed")
    print(name, result["status"], result["first_hit"], sha(report), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["prepare", "plain", "excerpt"])
    parser.add_argument("--out", type=Path, default=DATA / "conditions")
    parser.add_argument("--python", type=Path, default=Path(sys.executable))
    args = parser.parse_args()
    if args.stage == "prepare":
        prepare(args.out.resolve(), args.python.absolute())
    else:
        search(args.out.resolve(), args.stage)
