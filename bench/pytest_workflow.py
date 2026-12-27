"""Controlled integration check using actual adjacent boltons revisions and upstream tests."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from mosaic.workspace import digest, git, resolve

from .sources import DATA, HOME
from .study import atomic

FIXED = "6270b5e35ed902859df6188970eec5bee5ab73d1"
PARENT = "37ba6b2a3adde5795dee9195b255a4cb1d342a7b"
PATH = "boltons/iterutils.py"
TEST = "tests/test_iterutils.py"
FILES = [
    PATH,
    "boltons/__init__.py",
    "boltons/dictutils.py",
    "boltons/namedutils.py",
    TEST,
    "tests/conftest.py",
]


def create(root, repo):
    if not repo.exists():
        repo.mkdir()
        git(repo, "init", "-q", "-b", "local")
        git(
            repo, "fetch", "--depth=2", "--no-tags", "https://github.com/mahmoud/boltons.git", FIXED
        )
    if resolve(repo, FIXED) != FIXED or resolve(repo, FIXED + "^") != PARENT:
        raise ValueError("different commit pair")
    files = {p: git(repo, "show", f"{FIXED}:{p}") for p in FILES}
    for path, data in files.items():
        p = root / path
        if p.exists() and path == PATH:
            continue
        if p.exists() and p.read_bytes() != data:
            raise ValueError("upstream test or dependency changed")
        p.parent.mkdir(exist_ok=True, parents=True)
        p.write_bytes(data)
    # Reverse exactly two complete changes from the human multi-fix commit.
    delta = git(
        repo, "diff", "--no-ext-diff", "--no-color", "--unified=3", FIXED, PARENT, "--", PATH
    )
    header, *groups = re.split(rb"(?=^@@ -)", delta, flags=re.MULTILINE)
    restore = []
    for name in (b"redundant", b"untyped_sorted"):
        candidates = [h for h in groups if b"def " + name + b"(" in h.partition(b"\n")[0]]
        if len(candidates) != 1:
            raise ValueError("cannot isolate original hunks")
        restore.append(candidates[0])

    def reverse(changes):
        with tempfile.TemporaryDirectory(prefix="mosaic-revert-") as tmp:
            dest = Path(tmp) / PATH
            dest.parent.mkdir()
            dest.write_bytes(files[PATH])
            git(
                tmp,
                "apply",
                "--no-index",
                "--whitespace=nowarn",
                "-",
                data=header + b"".join(changes),
            )
            return dest.read_bytes()

    original = reverse(restore)
    if (root / ".git").exists():
        if git(root, "show", "HEAD:" + PATH) != original:
            raise ValueError("different base")
    else:
        (root / PATH).write_bytes(original)
        git(root, "init", "-q", "-b", "fixture")
        git(root, "add", "--", *FILES)
        git(
            root,
            "-c",
            "user.name=Local",
            "-c",
            "user.email=test@localhost",
            "commit",
            "-qm",
            "two regressions",
        )
    if any(git(root, "show", "HEAD:" + p) != files[p] for p in FILES if p != PATH):
        raise ValueError("modified upstream tests")
    for name, change in zip(("one", "two"), restore, strict=True):
        path = root.parent / name / PATH
        path.parent.mkdir(exist_ok=True, parents=True)
        data = reverse([change])
        if path.exists() and path.read_bytes() != data:
            raise ValueError("changed fixture")
        path.write_bytes(data)
    return {p: digest(b) for p, b in files.items()}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=("fetch", "run"))
    p.add_argument("--root", type=Path, default=DATA / "pytest-workflow")
    p.add_argument("--repo", type=Path)
    args = p.parse_args()
    out = args.root.resolve()
    root = out / "project"
    if args.stage == "run" and not (root / ".git").exists():
        p.error("fetch and inspect the fixtures before running")
    root.mkdir(exist_ok=True, parents=True)
    pins = create(root, args.repo.resolve() if args.repo else out / "original")
    if args.stage == "fetch":
        print("Review upstream inputs", root, flush=True)
        return
    import pytest

    state = out / "state"

    def cli(action, *args):
        t = time.monotonic()
        r = subprocess.run(
            [sys.executable, "-B", "-m", "mosaic", "--state", state, action, *args],
            capture_output=True,
            cwd=HOME,
            check=False,
            timeout=5400,
        )
        if r.returncode:
            raise ValueError((action, r.stderr[-850:], r.stdout[-340:]))
        print(action, round(time.monotonic() - t, 1), flush=True)
        return json.loads(r.stdout)

    path = out / "task.json"
    if not path.exists():
        spec = cli(
            "discover",
            "--repo",
            root,
            "--runner",
            "pytest",
            "--start",
            TEST,
            "--path",
            PATH,
            "--timeout",
            "300",
            "--goal",
            "Restore both iterator behaviors",
        )
        atomic(path, spec)
    if not (state / "mosaic.sqlite3").exists():
        cli("init", path, "--repo", root)
    from mosaic.ledger import Ledger

    with Ledger(state) as log:
        if log.ws.spec != json.loads(path.read_bytes()) or log.ws.repo != root:
            raise ValueError("unexpected ledger")
        recorded = {s["run"]: s["tree"] for s in log.snapshots()}
        latest = log.latest()
    for name in ("one", "two"):
        if name not in recorded:
            cli("snapshot", name, "--worktree", out / name)
        elif recorded[name] != digest({PATH: (out / name / PATH).read_bytes().decode()}):
            raise ValueError("changed input")
    folder = (
        state / "results" / latest
        if latest
        else Path(cli("recover", "--coverage", "--budget", "1")["directory"])
    )
    r = json.loads((folder / "report.json").read_bytes())
    audit = cli("audit", folder / "report.json")
    if not (r["new_over_failed_pool"] and r["cross_run_required"] and audit["decision_replay"]):
        raise ValueError("failed to reconstruct")
    with Ledger(state) as log:
        rebuilt = log.ws.apply((folder / "solution.patch").read_bytes())
    if digest(rebuilt[PATH].encode()) != pins[PATH]:
        raise ValueError("different bytes from the independently committed source")
    marks = [
        {"tree": v["tree"], "failed": sorted(n for n, x in v["checks"].items() if not x)}
        for v in r["trace"] + r["confirmations"]
    ]
    data = {
        "fixed": FIXED,
        "parent": PARENT,
        "files": pins,
        "pytest": pytest.__version__,
        "observations": marks,
        "checks": len(r["names"]),
        "cost": r["cost"],
        "seconds": r["wall_seconds"],
        "choice": r["trace"][-1]["decision"],
        "reconstructed": digest(rebuilt[PATH].encode()),
    }
    atomic(out / "result.json", data)
    print("Recovered exact upstream source after", len(r["names"]), "checks", flush=True)


if __name__ == "__main__":
    main()
