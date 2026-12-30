"""Recover reviewed Git attempts against the committed tests in a single invocation."""

from __future__ import annotations

import fnmatch
import shlex
import tempfile
import time
from pathlib import Path

from .audit import audit
from .engine import recover
from .execution import discover
from .ledger import Ledger
from .workspace import MAX_TOTAL, Workspace, digest, git, path_ok, resolve

GOAL = "Restore the failing committed tests without losing existing passes."


def _paths(raw):
    if not raw:
        raise ValueError("empty patch")
    with tempfile.TemporaryDirectory(prefix="mosaic-scope-") as temp:
        stat = git(temp, "apply", "--numstat", "--no-index", "-z", "-", data=raw)
    records = [s.split(b"\t", 2) for s in stat.split(b"\0") if s]
    if not records or any(len(s) != 3 or b"-" in s[:2] for s in records):
        raise ValueError("expected an ordinary text patch")
    return {s[2].decode() for s in records}


def _chain(repo, base, branch):
    tip = resolve(repo, branch)
    ids = git(repo, "rev-list", "--first-parent", "--max-count=129", tip).decode().splitlines()
    if base not in ids or tip == base:
        raise ValueError(
            "expected between 1 and 128 commits after the base on the first-parent chain"
        )
    commits = list(reversed(ids[: ids.index(base)]))
    paths = set()
    parent = base
    for commit in commits:
        raw = git(
            repo,
            "diff",
            "--no-renames",
            "--no-ext-diff",
            "--no-textconv",
            "--name-only",
            "-z",
            parent,
            commit,
            "--",
        )
        paths.update(n.decode() for n in raw.split(b"\0") if n)
        parent = commit
    return commits, paths


def _check_scope(paths, start, pattern):
    if not paths:
        raise ValueError("no changed files")
    for path in sorted(paths):
        if not path_ok(path):
            raise ValueError(f"invalid editable path {path!r}")
        name = Path(path).name.casefold()
        inside = start != "." and (
            path == start or path.casefold().startswith(start.casefold() + "/")
        )
        if (
            inside
            or name in {"conftest.py", "pytest.ini", "pyproject.toml", "tox.ini", "setup.cfg"}
            or any(
                fnmatch.fnmatchcase(name, p)
                for p in ("test*.py", "*_test.py", (pattern or "test*.py").casefold())
            )
        ):
            raise ValueError(
                f"keep the committed test runner and tests fixed: {path}. Use source-only patches or an explicit Mosaic task."
            )


def prepare(repo, base, patches, branches, start, pattern):
    files = set()
    data = []
    chains = []
    if not patches and not branches:
        raise ValueError("supply at least one patch file or --branch REV")
    size = 0
    for file in patches:
        if not file.is_file():
            raise ValueError(f"not a patch file: {file}")
        size += file.stat().st_size
        if size > MAX_TOTAL:
            raise ValueError("patch inputs exceed 256 MB")
        raw = file.read_bytes()
        files.update(_paths(raw))
        data.append((file.name, raw))
    for ref in branches:
        commits, changed = _chain(repo, base, ref)
        files.update(changed)
        chains.append(commits)
    _check_scope(files, start, pattern)
    paths = sorted(files)
    # Decode every input before creating or appending to the user's ledger.
    spec = {
        "version": 1,
        "goal": GOAL,
        "paths": paths,
        "support": [],
        "checks": {"plan": ["unused"]},
    }
    with tempfile.TemporaryDirectory(prefix="mosaic-preflight-") as folder:
        state = Path(folder)
        ws = Workspace(repo, state, base, spec)
        snapshots = []
        distinct = {}
        retained = 0

        def remember(run, label, tree):
            nonlocal retained
            key = digest(tree)
            if key not in distinct:
                retained += sum(len((value or "").encode()) for value in tree.values())
                if retained > MAX_TOTAL:
                    raise ValueError("distinct rescue inputs exceed 256 MB")
                distinct[key] = tree
            snapshots.append((run, label, distinct[key], None))

        for name, raw in data:
            tree = ws.apply(raw)
            if tree == ws.base:
                raise ValueError(f"patch left the base unchanged: {name}")
            remember("patch-" + digest(raw), name, tree)
        for chain in chains:
            run = "branch-" + chain[-1]
            for commit in chain:
                tree = Workspace(repo, state, commit, spec).base
                remember(run, "git-" + commit, tree)
    return paths, snapshots


def rescue(
    state,
    repo,
    base,
    patches,
    branches,
    *,
    runner="unittest",
    start="tests",
    pattern=None,
    timeout=60,
    budget=24,
):
    if budget < 0:
        raise ValueError("budget must be nonnegative")
    begin = time.monotonic()
    root = Path(git(repo, "rev-parse", "--show-toplevel").decode().strip()).resolve()
    revision = resolve(root, base)
    paths, snaps = prepare(root, revision, patches, branches, start, pattern)
    existing = (state / "mosaic.sqlite3").exists()
    if existing:
        with Ledger(state) as prior:
            if (
                prior.ws.repo != root
                or prior.ws.revision != revision
                or prior.ws.spec.get("goal") != GOAL
            ):
                raise ValueError(
                    "different task in this ledger. Use --state with a fresh directory."
                )
    discovery = time.monotonic()
    task = discover(root, revision, paths, GOAL, start, pattern, timeout, runner=runner)
    discovery_seconds = time.monotonic() - discovery
    kwargs = {} if existing else {"repo": root, "spec": task, "revision": revision}
    with Ledger(state, **kwargs) as ledger:
        if ledger.ws.repo != root or ledger.ws.revision != revision or ledger.ws.spec != task:
            raise ValueError(
                "the checks or editable files changed. Use --state with a fresh directory."
            )
        if key := ledger.latest():
            audit(ledger, ledger.state / "results" / key / "report.json")
        before = len(ledger.snapshots())
        ledger.record_many(snaps)
        captured = len(ledger.snapshots())
        report, directory = recover(ledger, budget=budget, method="separate", reuse=True, repeat=2)
        path = directory / "report.json"
        receipt = audit(ledger, path)
        if not receipt["consistent"] or not receipt["decision_replay"]:
            raise ValueError("could not replay the search")
        status = report["status"]
        result = {
            "status": status,
            "state": str(ledger.state),
            "report": str(path),
            "base": revision,
            "paths": paths,
            "checks": len(ledger.ws.names),
            "snapshots": captured,
            "added": captured - before,
            "attempts": report["attempts"],
            "audited": True,
            "cost": report["cost"],
            "discovery_seconds": discovery_seconds,
            "discovery_processes": 1,
            "seconds": time.monotonic() - begin,
        }
        if report["winner"] is not None:
            result["patch"] = str(directory / "solution.patch")
        elif (directory / "next.json").is_file():
            result.update(
                next=str(directory / "next.json"),
                missing=report["residual"]["missing"],
                scope=report["residual"]["scope"],
            )
            if "scope_certificate" in report:
                result["scope_certificate"] = report["scope_certificate"]
        elif (directory / "recheck.json").is_file():
            result["recheck"] = str(directory / "recheck.json")
        return result


def describe(row):
    lines = [
        f"{row['status'].capitalize()} · {row['checks']} checks · {row['snapshots']} snapshots · {row['attempts']} new trials"
    ]
    command = ["mosaic", "--state", row["state"]]
    if "patch" in row:
        lines.extend(
            [
                "Review the patch before applying it.",
                shlex.join(["git", "apply", "--stat", row["patch"]]),
            ]
        )
    elif "next" in row:
        lines.extend(
            [
                "Still failing on the closest measured program",
                *["  " + repr(n) for n in row["missing"]],
                shlex.join(command + ["reproduce", row["next"]]),
            ]
        )
    elif "recheck" in row:
        lines.append("Inspect the inconclusive checks in " + repr(row["recheck"]))
    lines.append("Audit passed. Replay it with " + shlex.join(command + ["audit", row["report"]]))
    return "\n".join(lines)
