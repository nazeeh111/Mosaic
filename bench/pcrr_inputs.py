"""Read the frozen Repair-the-Repair release as data. Never run a downloaded script."""

from __future__ import annotations

import argparse
import concurrent.futures
import csv
import io
import json
import re
import urllib.request
from collections import Counter
from pathlib import Path

from .evidence import require, sha

REV = "02373f547ed37afeec8b7ed6a6e2bc5c664b438d"
ROOT = f"https://huggingface.co/datasets/DataRepo/pcrr-artifact/resolve/{REV}/data"
FILES = {
    "pcrr_v1_manifest.csv": "c6e3be8df77aa61e8f73fb98d20eca3e84e129cc35748ba38ca0b44df5ca9a73",
    "task_contracts.csv": "352025b143fedc830c010695c3d480a61ca68d76c72d39ad5224c307cc997d85",
}


def obtain(path, url, fetch, *, expected=None, limit=2_000_000):
    if path.is_file():
        data = path.read_bytes()
    else:
        require(fetch, f"missing {path}")
        req = urllib.request.Request(url, headers={"User-Agent": "Mosaic-reproduction"})
        with urllib.request.urlopen(req, timeout=90) as response:
            data = response.read(limit + 1)
    require(
        0 < len(data) <= limit and (not expected or sha(data) == expected),
        f"changed input {path.name}",
    )
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as f:
            f.write(data)
    return data


def roster(root, fetch=False):
    def rows(filename):
        data = obtain(root / filename, f"{ROOT}/{filename}", fetch, expected=FILES[filename])
        return list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"))))

    cases = rows("pcrr_v1_manifest.csv")
    checks = rows("task_contracts.csv")
    require(
        len(cases) == len(checks) == 67 and len({q["instance_id"] for q in cases}) == 43, "cohort"
    )
    tasks = {}
    for r, c in zip(cases, checks, strict=True):
        require(
            all(r[k] == c[k] for k in ("pcrr_id", "instance_id", "repo", "base_commit")),
            "contract join",
        )
        require(
            re.fullmatch(r"[a-f0-9]{40}", r["base_commit"])
            and re.fullmatch(r"[a-f0-9]{64}", r["candidate_patch_hash"])
            and r["membership_status"] == "PCRR_INCLUDED",
            "manifest",
        )
        task = r["instance_id"]
        require(
            re.fullmatch(r"[\w.-]+/[\w.-]+", r["repo"])
            and task.startswith(r["repo"].replace("/", "__") + "-")
            and task.rsplit("-", 1)[1].isdecimal(),
            "source identity",
        )
        meta = {
            "id": task,
            "repo": r["repo"],
            "base": r["base_commit"],
            "target": json.loads(c["fail_to_pass"]),
            "prior": json.loads(c["pass_to_pass"]),
        }
        q = tasks.setdefault(task, {**meta, "states": {}, "split": {}})
        require(all(q[k] == v for k, v in meta.items()), "different canonical contracts")
        q["states"][r["pcrr_id"]] = r["candidate_patch_hash"]
        q["split"][r["pcrr_id"]] = c["canonical_dataset"]
    require(sum(len(t["states"]) for t in tasks.values()) == 67, "duplicate states")
    return tasks


def patches(root, tasks, fetch=False):
    def read_one(row):
        case, oid = row
        key = f"patches/{oid}.diff"
        data = obtain(root / key, f"{ROOT}/{key}", fetch)
        text = data.decode().replace("\r\n", "\n")
        if sha(text.encode()) != oid:
            text = text.removesuffix("\n")
        require(sha(text.encode()) == oid, f"unrecognized patch {case}")
        return case, text

    jobs = [pair for t in tasks.values() for pair in t["states"].items()]
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as group:
        return dict(group.map(read_one, jobs))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("--fetch", action="store_true")
    args = p.parse_args()
    tasks = roster(args.root, args.fetch)
    print("tasks", len(tasks), sha(tasks), flush=True)
    print(Counter(t["repo"] for t in tasks.values()), flush=True)
    print("patches", len(patches(args.root, tasks, args.fetch)), flush=True)
