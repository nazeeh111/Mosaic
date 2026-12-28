"""Replay a priced Redis episode against real commands and the upstream Tcl fixture."""

from __future__ import annotations

import argparse
import json
import resource
import subprocess
import tarfile
import tempfile
import time
from pathlib import Path

from mosaic.adapters import import_trace
from mosaic.edits import Space
from mosaic.engine import solve
from mosaic.ledger import Ledger
from mosaic.workspace import digest, git

from .expand import pin
from .multilingual import LOCK, ROOT
from .sources import DATA, source
from .stream_checks import (
    DRIVER,
    MAKE,
    NAMES,
    PATH,
    build,
    environment,
    grid,
    offline,
    probe,
    server,
    sha,
    upstream,
)
from .study import atomic, patch
from .verify_transfer import RESULTS, require

CASE = "redis__redis-13338"
ARCHIVE = "ff7e0e68438d86f7907d5fb7f2db2b1022758fc1fd201266a203f25f077d8863"
CHANGES = "13db563a36958b5bc36b24b972b2671746a99787f163ff2185443e6bb21ffeef"
HERE = Path(__file__).resolve().parent
LABELS = ("terminal", "select", "adaptive", "paired", "additive", "whole", "random", "evolve")


def read(path):
    return json.loads(path.read_bytes())


def clock():
    c = resource.getrusage(resource.RUSAGE_CHILDREN)
    return time.monotonic(), time.process_time() + c.ru_utime + c.ru_stime


def spent(t):
    a, b = clock()
    return {"wall": a - t[0], "cpu": b - t[1]}


def prepare(folder, fetch=False):
    spec = read(LOCK)["inputs"][CASE]
    base = spec["base"]
    folder.mkdir(parents=True, exist_ok=True)
    archive = folder / "source.tar.gz"
    changes = folder / "changes.json"
    path = ROOT / spec["trajectory"]
    if fetch:
        source("https://codeload.github.com/redis/redis/tar.gz/" + base, ARCHIVE, archive)
        source(
            "https://api.github.com/repos/redis/redis/pulls/13338/files?per_page=100",
            CHANGES,
            changes,
        )
    require(
        sha(archive.read_bytes()) == ARCHIVE and sha(changes.read_bytes()) == CHANGES,
        "wrong Redis distribution",
    )
    require(sha(path.read_bytes()) == spec["sha256"], "wrong trajectory")
    root = folder / "extract" / ("redis-" + base)
    if fetch and not root.exists():
        with tarfile.open(archive) as t:
            for member in t:
                name = Path(member.name)
                require(
                    not name.is_absolute()
                    and name.parts[0] == root.name
                    and ".." not in name.parts,
                    "unexpected tar member",
                )
                if member.isdir() or any(p.startswith(".env") for p in name.parts):
                    continue
                require(member.isfile(), "non-regular Redis input")
                data = t.extractfile(member).read()
                dest = root.parent / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                with dest.open("xb") as out:
                    out.write(data)
                if member.mode & 0o111:
                    dest.chmod(0o700)
    require(sha((root / PATH).read_bytes()) == spec["files"][PATH], "Redis build base drift")
    record = root.parent / "base.sha"
    if not record.exists():
        record.write_text(spec["files"][PATH])
    require(record.read_text() == spec["files"][PATH], "different build")
    return root, changes, path


def pool(root, path):
    """Only text snapshots at the pinned editable path may enter the search."""
    labels = read(RESULTS / "multilingual.json")["cases"][CASE]
    with tempfile.TemporaryDirectory(prefix="lag-import-") as tmp:
        d = Path(tmp)
        repo = d / "source"
        dest = repo / PATH
        dest.parent.mkdir(parents=True)
        dest.write_bytes((root / PATH).read_bytes())
        git(repo, "init", "-q", "-b", "main")
        git(repo, "add", PATH)
        git(
            repo,
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@localhost",
            "commit",
            "-qm",
            "verified base",
        )
        with Ledger(
            d / "ledger",
            repo,
            {
                "version": 1,
                "paths": [PATH],
                "goal": "Import stream edits",
                "checks": {"unused": ["false"]},
            },
        ) as ledger:
            info = import_trace(ledger, "gemini", path, usd=labels["reported_usd"])
            states = list(dict.fromkeys(r["tree"] for r in ledger.snapshots()))
            terminal = [r["tree"] for r in ledger.snapshots() if r["label"] == "terminal"]
            require(
                sorted(states) == labels["states"] and terminal == [labels["terminal"]],
                "different trajectory states",
            )
            require(
                info["observed_span"] == labels["observed_span_s"] and not info["rejected"],
                "different captured events",
            )
            return ledger.ws.base, {key: ledger.tree(key) for key in states}, labels


def fixed(base, changes):
    (entry,) = [r for r in read(changes) if r["filename"] == PATH]
    text = f"--- a/{PATH}\n+++ b/{PATH}\n" + entry["patch"] + "\n"
    with tempfile.TemporaryDirectory(prefix="lag-fixed-") as tmp:
        src = Path(tmp) / PATH
        src.parent.mkdir()
        src.write_text(base[PATH])
        git(Path(tmp), "apply", "--no-index", "--whitespace=nowarn", "-", data=text.encode())
        return {PATH: src.read_text()}


def replay(folder, out):
    root, changes, path = prepare(folder)
    out.mkdir(parents=True, exist_ok=True)
    require(not (out / "summary.json").exists(), "complete run already present")
    code = {
        str(p.relative_to(HERE.parent)): sha(p.read_bytes())
        for p in [
            Path(__file__).resolve(),
            HERE / "stream_checks.py",
            DRIVER,
            *sorted((HERE.parent / "mosaic").glob("*.py")),
        ]
    }
    identity = {
        "code": code,
        "archive": ARCHIVE,
        "changes": CHANGES,
        "inputs": read(LOCK)["inputs"][CASE],
        "compiler": subprocess.check_output(["cc", "--version"], text=True).splitlines()[0],
    }
    pin(out / "identity.json", identity)
    initial = clock()
    base, inputs, labels = pool(root, path)
    trees = {digest(base): base, **inputs}
    script_start = spent(initial)

    def run(tree, stage, index=0):
        key = digest(tree)
        dest = out / f"{stage}-{key}-{index}.json"
        if not dest.exists():
            start = clock()
            payload, seconds = build(root, tree[PATH].encode())
            compiled = spent(start)
            timer = clock()
            with server(payload) as query:
                tests = probe(query) if stage in ("public", "reference") else None
                if stage != "public":
                    check = upstream(query, changes)
                    cases = grid(query)
                    require(len(cases) == 76, "grid size")
                else:
                    check = cases = None
            cost = spent(timer)
            row = {
                "tree": key,
                "stage": stage,
                "repeat": index,
                "source": sha(tree[PATH].encode()),
                "patch": sha(patch(base, tree)),
                "binary": sha(payload),
                "compile": compiled,
                "relink_seconds": seconds,
                "checks": tests,
                "upstream": check,
                "grid": cases,
                "test": cost,
            }
            atomic(dest, row)
            print(
                stage,
                index,
                key[:10],
                tests,
                check,
                round(compiled["wall"] + cost["wall"], 2),
                flush=True,
            )
        r = read(dest)
        require(
            (r["tree"], r["stage"], r["repeat"], r["source"])
            == (key, stage, index, sha(tree[PATH].encode())),
            "wrong saved trial",
        )
        return r

    public = {}

    def measure(tree, role):
        key = digest(tree)
        trees[key] = tree
        if key not in public:
            public[key] = run(tree, "public")
        checks = public[key]["checks"]
        require(
            set(checks) == set(NAMES) and all(type(v) is bool for v in checks.values()), "bad probe"
        )
        return {"passed": sum(1 << i for i, n in enumerate(NAMES) if checks[n])}

    fixed_path = out / "sealed.json"
    if not fixed_path.exists():
        decisions = {}
        for name in LABELS:
            start = clock()
            selected = [inputs[labels["terminal"]]] if name == "terminal" else list(inputs.values())
            space = Space(base, selected)
            setup = spent(start)
            # All policies consume the same saved measurements. Time the
            # planning pass separately so a shared cache cannot bias the charge.
            args = {
                "method": "adaptive" if name in ("terminal", "select") else name,
                "seed": 378,
                "reduce": True,
                "budget": 0 if name in ("terminal", "select") else 12,
            }
            decision = solve(space, NAMES, measure, **args)
            start = clock()
            replayed = solve(space, NAMES, measure, **args)
            planning = spent(start)
            require(decision["trace"] == replayed["trace"], "changed planner decision")
            tree = (
                digest(space.render(decision["winner"])) if decision["winner"] is not None else None
            )
            decision.pop("elapsed")
            decisions[name] = {**decision, "tree": tree, "setup": setup, "planning": planning}
            print(name, decision["status"], decision["first_hit"], flush=True)
        pin(fixed_path, decisions)
    decisions = read(fixed_path)
    require(set(decisions) == set(LABELS), "missing search")
    space = Space(base, list(inputs.values()))
    masks, complete = space.universe()
    require(complete and len(masks) == 8, "unexpected edit space")
    for mask in masks:
        tree = space.render(mask)
        measure(tree, "enumeration")
    require(len(trees) == 8, "tree count")
    reference = fixed(base, changes)
    settings = [run(reference, "reference", i) for i in range(2)]
    require(all(all(r["checks"].values()) and r["upstream"] for r in settings), "positive control")
    expected = settings[0]["grid"]
    require(settings[1]["grid"] == expected, "changing reference")
    outputs = {v["tree"] for v in decisions.values() if v["tree"] is not None}
    gate = {}
    for key in sorted(trees):
        runs = [run(trees[key], "gate")]
        if key in outputs or (runs[0]["upstream"] and runs[0]["grid"] == expected):
            runs.append(run(trees[key], "gate", 1))
        gate[key] = runs
    require(
        not gate[digest(base)][0]["upstream"] and gate[digest(base)][0]["grid"] != expected,
        "negative control",
    )
    result = {
        "case": CASE,
        "identity": identity,
        "worker": labels,
        "base": digest(base),
        "inputs": list(inputs),
        "setup": script_start,
        "searches": decisions,
        "public": public,
        "reference": settings,
        "gate": gate,
        "run_clock": spent(initial),
    }
    atomic(out / "summary.json", result)
    print(
        "confirmed",
        [
            (
                k[:10],
                sum(a != b for a, b in zip(v[0]["grid"], expected, strict=True)),
                v[0]["upstream"],
            )
            for k, v in gate.items()
        ],
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=DATA / "redis-data")
    p.add_argument("--out", type=Path, default=DATA / "stream-lag")
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--compile", action="store_true")
    opts = p.parse_args()
    location = opts.root.resolve()
    if opts.fetch or opts.compile:
        base_dir, _, _ = prepare(location, opts.fetch)
        if opts.compile:
            offline(base_dir)
            before = clock()
            subprocess.run(MAKE, cwd=base_dir, env=environment(location), check=True)
            print("toolchain time", spent(before))
    else:
        replay(location, opts.out.resolve())
