"""Execute the two opposing controls before opening any new transfer search."""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from .collective_runtime import clock, spent
from .evidence import ROOT, read, require, sha
from .pcrr_gate import apply_delta
from .pcrr_run import classify
from .pcrr_transfer import LOCK, programs, roster
from .study import atomic, patch

RUNNER = ROOT / "pcrr_native.py"


def execute(root, common, tree, profile=None, *, physical=False):
    start = clock()
    script = common["interpreter"]
    with tempfile.TemporaryDirectory(prefix="paired-") as tmp:
        repo = Path(tmp).resolve() / "repo"
        shutil.copytree(root, repo)
        if common["case"].startswith("pytest-dev"):
            # Git archives omit the setuptools_scm-generated version module.
            version = LOCK[common["case"]]["version"] + ".0"
            with (repo / "src/_pytest/_version.py").open("x") as stream:
                stream.write(f"version = {version!r}\n")
        if physical:
            base = {p: (repo / p).read_bytes().decode() for p in tree}
            body = patch(base, tree)
            if body:
                apply_delta(repo, body)
        else:
            for p, body in tree.items():
                (repo / p).write_bytes(body.encode())

        def check():
            require(
                all((repo / p).read_bytes() == v.encode() for p, v in tree.items())
                and all(sha((repo / p).read_bytes()) == h for p, h in common["tests"].items()),
                "changed files",
            )

        check()
        args = [script, "-I", "-B", str(RUNNER)]
        req = {
            "pure": common["pure"],
            "names": common["names"],
            "paths": list(tree),
            **(profile or {}),
        }
        env = {
            "HOME": tmp,
            "TMPDIR": tmp,
            "PATH": str(Path(script).parent) + os.pathsep + os.defpath,
            "LANG": "en_US.UTF-8",
            "TZ": "UTC",
            "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONPATH": os.pathsep.join([str(repo / "src"), str(repo), req["pure"]]),
        }
        try:
            proc = subprocess.run(
                args,
                cwd=repo,
                check=False,
                capture_output=True,
                env=env,
                input=json.dumps(req).encode(),
                timeout=600,
            )
        except subprocess.TimeoutExpired:
            row = {"error": "timeout"}
        else:
            if proc.returncode:
                row = {"error": proc.stderr.decode(errors="replace")[-3400:]}
            else:
                row = json.loads(proc.stdout)
        check()
    return {**row, "time": spent(start)}


def inputs(root, key, task):
    folder = root / "transfer"
    state, repo, code = programs(root, key)
    env = "legacy" if key.startswith("pytest-dev") else "apps"
    common = {
        "case": key,
        "interpreter": str(folder / env / "bin/python"),
        "pure": str(folder / "pure"),
        "tests": state["tests"],
        "names": task["target"] + task["prior"],
        "runner": sha(
            [
                sha(RUNNER.read_bytes()),
                sha(Path(__file__).read_bytes()),
                *(sha(p.read_bytes()) for p in sorted((ROOT / "pcrr-lock").glob("*.txt"))),
            ]
        ),
    }
    require(len(set(common["names"])) == len(common["names"]), "duplicate labels")
    return state, repo, code, common


def controls(root, key, task, dest, *, replay=False):
    st, repo, code, common = inputs(root, key, task)
    rows = {}
    if not task["prior"]:
        return st, repo, code, common, rows
    path = dest / key
    path.mkdir(parents=True, exist_ok=True)
    for oid, tree in code.items():
        identity = sha([common, oid])
        outfile = path / (oid + ".json")
        if not outfile.exists():
            require(not replay, "missing control")
            atomic(outfile, {"identity": identity, "result": execute(repo, common, tree)})
        rec = read(outfile)
        require(rec["identity"] == identity, "new control directory required")
        r = rows[oid] = rec["result"]
        if not replay:
            print(
                key,
                oid[:7],
                r["time"],
                len(r.get("failed", [])),
                r.get("error", "")[-260:].strip(),
                flush=True,
            )
    for name, entry in st["states"].items():
        if not replay and "tree" in entry:
            c = classify(task, rows[st["base"]], rows[entry["tree"]])
            print(name, c["status"], len(c.get("regressions", [])), flush=True)
    return st, repo, code, common, rows


def calibrate(*args):
    controls(*args)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("keys", nargs="*")
    p.add_argument("--jobs", type=int, default=2)
    args = p.parse_args()
    root = args.root.resolve()
    tasks = roster(root / "data")
    batch = args.keys or sorted(LOCK)
    with concurrent.futures.ProcessPoolExecutor(args.jobs) as group:
        pending = [group.submit(calibrate, root, k, tasks[k], args.out.resolve()) for k in batch]
        for job in pending:
            job.result()
