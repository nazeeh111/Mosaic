"""Rebuild the 22 project snapshots and 35 production-only candidate overlays."""

from __future__ import annotations

import argparse
import concurrent.futures
import re
import tarfile
import tempfile
from pathlib import Path

from mosaic.workspace import git, path_ok

from .evidence import ROOT, read, require, sha
from .pcrr_inputs import patches, roster
from .pcrr_sources import REPOS, source
from .sources import apply
from .study import atomic

LOCK = read(ROOT / "pcrr-sources.json")
require(
    sha(LOCK) == "e91101dd30f0d7a548a0dd67240a6d79ff4cbfc186a3183ea95a86582116e350", "source pins"
)


def selected(text, package):
    # Select only the production paths for each project. An attempt may
    # include reproduction notebooks, tests or complete build directories.
    selected = []
    paths = []
    omitted = []
    for chunk in re.split(r"(?m)(?=^diff --git )", text):
        if not chunk.strip():
            continue
        targets = re.findall(r"(?m)^\+\+\+ b/([^\t\r\n]+)", chunk)
        if not targets or not any(p.startswith(package + "/") for p in targets):
            omitted.extend(targets or ["unselected"])
            continue
        require(len(targets) == 1, "unexpected combined patch")
        name = targets[0]
        require(
            path_ok(name)
            and name.endswith(".py")
            and "tests" not in Path(name).parts
            and re.findall(r"(?m)^--- a/([^\t\r\n]+)", chunk) == targets,
            "expected named Python edits",
        )
        paths.append(name)
        selected.append(chunk if chunk.endswith("\n") else chunk + "\n")
    require(selected and len(paths) == len(set(paths)), "no unique production change")
    return "".join(selected), paths, len(omitted)


def unpack(archive, root, pkg):
    with tarfile.open(archive) as handle:
        for entry in handle:
            if not entry.isfile():
                continue
            fields = entry.name.split("/")[1:]
            if not fields or fields[0] not in ({pkg, "tests"} if pkg == "django" else {pkg}):
                continue
            require(
                all(s not in ("", ".", "..", ".git") and "\\" not in s for s in fields),
                "archive path",
            )
            if any(s == ".env" or s.startswith(".env.") for s in fields):
                continue
            path = root.joinpath(*fields)
            path.parent.mkdir(exist_ok=True, parents=True)
            with path.open("xb") as out:
                out.write(handle.extractfile(entry).read())


def prepare(root, key, task, versions):
    pin = LOCK[key]
    pkg = task["repo"].split("/")[0]
    require(
        task["repo"] in REPOS and task["base"] == pin["base"] and task["repo"] == pin["repo"],
        "project",
    )
    output = root / "trees" / key
    source(root, task, False, pin["archive"])
    delta = (root / "tests" / (key + ".diff")).read_bytes()
    require(pin["tests"] == sha(delta), "test patch")
    names = re.findall(r"(?m)^\+\+\+ b/([^\t\r\n]+)", delta.decode())
    require(
        names and all("tests" in Path(p).parts and path_ok(p) for p in names), "test-only patch"
    )
    data = {i: selected(versions[i], pkg) for i in task["states"]}
    files = sorted({p for _, paths, _ in data.values() for p in paths})
    require(not set(files) & set(names), "target overlaps tests")
    output.parent.mkdir(exist_ok=True, parents=True)
    if not output.exists():
        with tempfile.TemporaryDirectory(dir=output.parent, prefix="stage-") as temp:
            scratch = Path(temp) / "repo"
            unpack(root / "base" / (key + ".tar.gz"), scratch, pkg)
            git(scratch, "apply", "--no-index", "--whitespace=nowarn", "-", data=delta)
            scratch.rename(output)
    # Test changes are write-once. Verify Git can reverse them before reuse.
    git(output, "apply", "--no-index", "--reverse", "--check", "-", data=delta)
    base = {p: (output / p).read_bytes().decode() for p in files}
    states = {}
    for label, (body, paths, omitted) in data.items():
        try:
            tree = apply(base, body)
        except ValueError:
            states[label] = {"status": "unapplied", "omitted": omitted}
            continue
        require({p for p in files if tree[p] != base[p]} == set(paths), "projected paths")
        states[label] = {"status": "applied", "omitted": omitted, "tree": sha(tree)}
        for p in files:
            dest = root / "overlays" / label / p
            dest.parent.mkdir(exist_ok=True, parents=True)
            if not dest.exists():
                with dest.open("xb") as f:
                    f.write(tree[p].encode())
            require(dest.read_bytes() == tree[p].encode(), "changed candidate")
    record = {
        "id": key,
        "base": sha(base),
        "states": states,
        "paths": files,
        "tests": names,
        "test_files": {p: sha((output / p).read_bytes()) for p in names},
    }
    dest = root / "state" / (key + ".json")
    dest.parent.mkdir(exist_ok=True)
    if not dest.exists():
        atomic(dest, record)
    require(read(dest) == record, "modified setup")
    print(key, len(states), [k for k, v in states.items() if v["status"] != "applied"], flush=True)
    return record


def run(root):
    tasks = roster(root / "data")
    versions = patches(root / "data", tasks)
    keys = sorted(LOCK, key=lambda k: (not k.endswith("13660"), k))
    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        futures = [pool.submit(prepare, root, k, tasks[k], versions) for k in keys]
        results = [q.result() for q in futures]
    print("inventory", len(results), sha(results), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    run(parser.parse_args().folder.resolve())
