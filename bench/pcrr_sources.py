"""Verify source archives and extract only the test side of selected SWE-bench cases."""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import re
import tarfile
from pathlib import Path

from .evidence import ROOT, read, require, sha
from .pcrr_inputs import obtain, roster

SPLITS = {
    "Lite": (
        "6ec7bb89b9342f664a54a6e0a6ea6501d3437cc2",
        "7a21f37b8bc179c7db5beeb14e88ac538ba283455c776e6b2535bbfb6e3551b4",
    ),
    "Verified": (
        "c104f840cc67f8b6eec6f759ebc8b2693d585d4a",
        "a45b1fe4e2f0c8390b2b2938ac83e92ed5979000856808f3679c07812e9e6dcd",
    ),
}
REPOS = ("django/django", "sympy/sympy")


def contracts(folder, tasks, fetch=False):
    import duckdb

    by_split = {}
    for label, (rev, checksum) in SPLITS.items():
        location = folder / (label.lower() + ".parquet")
        obtain(
            location,
            f"https://huggingface.co/datasets/princeton-nlp/SWE-bench_{label}/resolve/{rev}/data/test-00000-of-00001.parquet",
            fetch,
            expected=checksum,
            limit=20_000_000,
        )
        con = duckdb.connect(
            config={
                "threads": 1,
                "autoinstall_known_extensions": False,
                "autoload_known_extensions": False,
            }
        )
        try:
            rows = con.execute(
                "SELECT instance_id,repo,base_commit,version,test_patch,FAIL_TO_PASS,PASS_TO_PASS FROM read_parquet(?)",
                [str(location.resolve())],
            ).fetchall()
        finally:
            con.close()
        by_split[label] = {
            k: (repo, base, version, tests, json.loads(target), json.loads(prior))
            for k, repo, base, version, tests, target, prior in rows
        }
    for k, t in tasks.items():
        seen = []
        for label in sorted(set(t["split"].values())):
            repo, base, version, tests, target, prior = by_split[label][k]
            require((repo, base) == (t["repo"], t["base"]), f"wrong commit {k}")
            seen.append({"changes": tests, "version": version, "target": target, "prior": prior})
        require(all(x == seen[0] for x in seen), f"multiple task contracts for {k}")
        yield k, seen[0]


def source(root, task, fetch=False, expected=None):
    path = root / "base" / (task["id"] + ".tar.gz")
    rev = task["base"]
    return obtain(
        path,
        f"https://codeload.github.com/{task['repo']}/tar.gz/{rev}",
        fetch,
        expected=expected,
        limit=100_000_000,
    )


def prepare(root, fetch=False):
    tasks = {k: t for k, t in roster(root / "data", fetch).items() if t["repo"] in REPOS}
    pins = ROOT / "pcrr-sources.json"
    frozen = read(pins) if pins.exists() else {}
    result = {}
    for k, c in contracts(root, tasks, fetch):
        require(c["changes"] and re.fullmatch(r"[0-9.]+", c["version"]), f"missing test patch {k}")
        text = c["changes"].encode()
        p = root / "tests" / (k + ".diff")
        p.parent.mkdir(exist_ok=True)
        if not p.exists():
            with p.open("xb") as out:
                out.write(text)
        require(p.read_bytes() == text, "test file changed")
        task = tasks[k]
        equal = all(sorted(c[label]) == sorted(task[label]) for label in ("target", "prior"))
        result[k] = {
            "repo": task["repo"],
            "base": task["base"],
            "version": c["version"],
            "tests": sha(text),
            "states": len(task["states"]),
            "target": len(c["target"]),
            "prior": len(c["prior"]),
            "same_tests": equal,
        }
        print(k, c["version"], len(c["target"]), len(c["prior"]), equal, flush=True)

    def download(k):
        raw = source(root, tasks[k], fetch, frozen.get(k, {}).get("archive"))
        with tarfile.open(root / "base" / (k + ".tar.gz")) as tf:
            top = tf.next()
            require(top and top.name.endswith(tasks[k]["base"]), "archive identity")
        print("verified", k, len(raw), flush=True)
        return k, sha(raw)

    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as workers:
        for k, identity in workers.map(download, tasks):
            result[k]["archive"] = identity
    if frozen:
        require(frozen == result, "pinned metadata changed")
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--fetch", action="store_true")
    args = p.parse_args()
    data = prepare(args.folder, args.fetch)
    output = args.folder / "sources.json"
    if not output.exists():
        with output.open("x") as dest:
            dest.write(json.dumps(data, indent=2, sort_keys=True) + "\n")
    require(read(output) == data, "earlier results differ")
    print("cohort", sha(data), flush=True)
