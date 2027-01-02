"""Prepare the prospective pytest, Sphinx and pylint study from the same release."""

from __future__ import annotations

import argparse
import re
import tarfile
import tempfile
from pathlib import Path

from mosaic.workspace import path_ok

from .evidence import ROOT, read, require, sha
from .pcrr_checkout import selected
from .pcrr_controls import roster
from .pcrr_decisions import persist
from .pcrr_gate import apply_delta
from .pcrr_inputs import obtain, patches
from .pcrr_sources import contracts, source
from .sources import apply
from .study import atomic

LOCK = read(ROOT / "pcrr-transfer.json")
require(
    sha(LOCK) == "5b11e1d122f8efd299f317e775b8849adf8a34558b3c2aa8cce1772202c12b18",
    "transfer cohort",
)
EXTRA = {
    "wrapt": (
        "wrapt-1.13.3",
        "eb/f6/d81ccf43ac2a3c80ddb6647653ac8b53ce2d65796029369923be06b815b8",
        "1fea9cd438686e6682271d36f3481a9f3636195578bab9ca3382e2f5f01fc185",
    ),
    "lazy_object_proxy": (
        "lazy-object-proxy-1.10.0",
        "2c/f0/f02e2d150d581a294efded4020094a371bbab42423fe78625ac18854d89b",
        "78247b6d45f43a52ef35c25b5581459e85117225408a4128a3daf8bf9648ac69",
    ),
}


def supply(path, body):
    path.parent.mkdir(exist_ok=True, parents=True)
    if not path.exists():
        with path.open("xb") as f:
            f.write(body)
    require(path.read_bytes() == body, "different pinned file")


def pure(folder, fetch):
    for mod, (name, href, pin) in EXTRA.items():
        dest = folder / (name + ".tar.gz")
        obtain(
            dest, f"https://files.pythonhosted.org/packages/{href}/{dest.name}", fetch, expected=pin
        )
        with tarfile.open(dest) as archive:
            for f in archive:
                prefix = f"{name}/src/{mod}/"
                if (
                    f.isfile()
                    and f.name.startswith(prefix)
                    and re.fullmatch(r"\w+\.py", f.name[len(prefix) :])
                ):
                    supply(folder / "pure" / mod / Path(f.name).name, archive.extractfile(f).read())


def fetch_inputs(root, fetch):
    ts = roster(root / "data", fetch)
    picked = {k: ts[k] for k in LOCK}
    folder = root / "transfer"
    folder.mkdir(exist_ok=True)
    pure(folder, fetch)
    for key, contract in contracts(root, picked, fetch):
        t = ts[key]
        pin = LOCK[key]
        require(
            t["base"] == pin["base"]
            and t["repo"] == pin["repo"]
            and contract["version"] == pin["version"]
            and all(sorted(t[g]) == sorted(contract[g]) for g in ("prior", "target")),
            "transfer labels",
        )
        changes = contract["changes"].encode()
        require(sha(changes) == pin["tests"], "test patch")
        supply(folder / "tests" / (key + ".diff"), changes)
        source(folder, t, fetch, pin["archive"])
    return ts, patches(root / "data", picked, fetch)


def project(text, pkg):
    if not text.startswith("diff --git "):
        # One submission is a plain multi-file unified diff.
        text = re.sub(r"(?m)^--- a/([^\r\n]+)\n\+\+\+ b/\1\n", r"diff --git a/\1 b/\1\n\g<0>", text)
    return selected(text, pkg)


def unpack(folder, repo, key):
    pin = LOCK[key]
    with tarfile.open(folder / "base" / (key + ".tar.gz")) as tar:
        for f in tar:
            if not f.isfile():
                continue
            prefix, _, name = f.name.partition("/")
            if not prefix.endswith(pin["base"]):
                raise ValueError("commit")
            parts = name.split("/")
            if parts[0] not in {
                "pylint",
                "src",
                "testing",
                "tests",
                "sphinx",
                "tox.ini",
                "setup.cfg",
                "pytest.ini",
                "conftest.py",
                "pyproject.toml",
            }:
                continue
            require(
                all(
                    s not in ("", ".", "..", ".git", ".env")
                    and not s.startswith(".env.")
                    and "\\" not in s
                    for s in parts
                ),
                "path",
            )
            supply(repo / name, tar.extractfile(f).read())
    changes = (folder / "tests" / (key + ".diff")).read_bytes()
    paths = re.findall(r"(?m)^\+\+\+ b/(.+?)$", changes.decode())
    require(
        sha(changes) == pin["tests"]
        and paths
        and all(p.startswith(("testing/", "tests/")) and path_ok(p) for p in paths),
        "test scope",
    )
    apply_delta(repo, changes)
    return paths


def prepare(root, key, ts, versions):
    t = ts[key]
    folder = root / "transfer"
    pkg = "src" if key.startswith("pytest-") else t["repo"].split("/")[1]
    records = {}
    active = {}
    for label in t["states"]:
        text, paths, omitted = project(versions[label], pkg)
        require(len(paths) == 1, "one production path")
        records[label] = {"omitted": omitted}
        active[label] = (text, paths[0])
    require(len({p for _, p in active.values()}) == 1, "projection")
    src = next(iter(active.values()))[1]
    out = folder / "repos" / key
    out.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        repo = Path(tmp) / "repo"
        files = unpack(folder, repo, key)
        base = {src: (repo / src).read_bytes().decode()}
        tests = {name: sha((repo / name).read_bytes()) for name in files}
        if not out.exists():
            repo.rename(out)
        require(
            (out / src).read_bytes().decode() == base[src]
            and all(sha((out / p).read_bytes()) == h for p, h in tests.items()),
            "source changed",
        )
    for label, (body, _) in active.items():
        try:
            tree = apply(base, body)
        except ValueError:
            records[label]["status"] = "unapplied"
            continue
        records[label].update(tree=sha(tree), status="eligible" if t["prior"] else "no_prior")
        supply(folder / "overlays" / label / src, tree[src].encode())
    state = {"base": sha(base), "id": key, "tests": tests, "path": src, "states": records}
    target = folder / "state" / (key + ".json")
    target.parent.mkdir(exist_ok=True)
    if not target.exists():
        atomic(target, state)
    require(read(target) == state, "inputs changed")
    print(key, src, [(k, r["status"]) for k, r in records.items()], flush=True)
    return state


def programs(root, key):
    folder = root / "transfer"
    state = read(folder / "state" / (key + ".json"))
    repo = folder / "repos" / key
    for name, pin in state["tests"].items():
        require(sha((repo / name).read_bytes()) == pin, "test bytes")
    src = state["path"]
    code = {}

    def load(here, oid):
        tree = {src: (here / src).read_bytes().decode()}
        require(sha(tree) == oid, "program bytes")
        code[oid] = tree

    load(repo, state["base"])
    for label, r in state["states"].items():
        if "tree" in r:
            load(folder / "overlays" / label, r["tree"])
    return state, repo, code


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("--fetch", action="store_true")
    args = p.parse_args()
    base = args.root.resolve()
    tasks, edits = fetch_inputs(base, args.fetch)
    inventory = {k: prepare(base, k, tasks, edits) for k in LOCK}
    persist(base / "transfer" / "inventory.json", inventory)
