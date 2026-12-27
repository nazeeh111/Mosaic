"""Fetch public inputs or verify a local archive. Never execute submissions here."""

from __future__ import annotations

import argparse
import json
import os
import re
import tarfile
import tempfile
import urllib.request
from collections import Counter
from pathlib import Path

from mosaic.workspace import digest, git, path_ok

HOME = Path(__file__).resolve().parents[1]
DATA = Path(os.environ.get("MOSAIC_BENCH_DATA", HOME / "work")).resolve()
LOCK = Path(__file__).with_name("sources.json")
REVISION = "203cc8fa5b8322983445b314da7038b8b6653d5f"
PUBLIC = f"https://raw.githubusercontent.com/SWE-bench/experiments/{REVISION}/evaluation/verified"
CASES = {
    "14315": ["django/db/backends/base/client.py", "django/db/backends/postgresql/client.py"],
    "19783": ["sympy/physics/quantum/dagger.py", "sympy/physics/quantum/operator.py"],
    "10999": ["django/utils/dateparse.py"],
    "11206": ["django/utils/numberformat.py"],
    "14531": ["sympy/printing/str.py", "sympy/printing/python.py", "sympy/printing/printer.py"],
    "17139": ["sympy/simplify/fu.py"],
    "17655": ["sympy/geometry/point.py"],
    "1142": ["requests/models.py"],
    "1921": ["requests/structures.py", "requests/sessions.py"],
    "5414": ["requests/models.py"],
}
DEV = ("14315", "19783")
HISTORICAL = tuple(CASES)
TRANSFER = {
    "14631": ["django/forms/forms.py", "django/forms/boundfield.py", "django/forms/fields.py"],
    "12406": ["django/forms/models.py", "django/forms/widgets.py"],
    "14248": [
        "sympy/printing/str.py",
        "sympy/printing/pretty/pretty.py",
        "sympy/printing/latex.py",
    ],
    "16597": [
        "sympy/core/assumptions.py",
        "sympy/assumptions/ask.py",
        "sympy/assumptions/handlers/ntheory.py",
    ],
}
CASES.update(TRANSFER)
EXPANSION = {
    "12262": ["django/template/library.py", "django/template/base.py"],
    "14534": ["django/forms/boundfield.py", "django/forms/widgets.py"],
    "15103": ["django/utils/html.py", "django/template/defaultfilters.py"],
    "16429": ["django/utils/timesince.py", "django/utils/timezone.py"],
    "16667": ["django/forms/widgets.py", "django/forms/fields.py"],
    "13091": ["sympy/core/basic.py", "sympy/core/expr.py", "sympy/core/numbers.py"],
    "15809": ["sympy/functions/elementary/miscellaneous.py", "sympy/core/operations.py"],
    "20438": [
        "sympy/sets/sets.py",
        "sympy/sets/handlers/issubset.py",
        "sympy/sets/handlers/comparison.py",
        "sympy/core/relational.py",
    ],
}
CASES.update(EXPANSION)


def manifest(*, expanded=False):
    lock = json.loads(LOCK.read_text())
    lock["tasks"].update(lock["transfer"])
    if expanded:
        extra = json.loads(LOCK.with_name("expansion.json").read_text())
        lock["tasks"].update(extra["tasks"])
        lock["submissions"].update(extra["submissions"])
        lock["revisions"] = dict.fromkeys(extra["submissions"], extra["revision"])
    return lock


def source(url, sha, path):
    if path.exists():
        blob = path.read_bytes()
    else:
        with urllib.request.urlopen(url, timeout=90) as resp:
            blob = resp.read(128_000_001)
        if digest(blob) != sha:
            raise ValueError(f"upstream bytes changed at {url}")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(blob)
    if digest(blob) != sha:
        raise ValueError(f"local source mismatch at {path}")
    return blob


def read_predictions(lock, download=False):
    for name, hashes in sorted(lock["submissions"].items()):
        revision = lock.get("revisions", {}).get(name, REVISION)
        folder = f"{PUBLIC.replace(REVISION, revision)}/{name}"
        preds = DATA / "pred" / (name + ".jsonl")
        labels = DATA / "result" / (name + ".json")
        if not download and not (preds.exists() and labels.exists()):
            raise ValueError("run python -m bench.sources first")
        raw = source(f"{folder}/all_preds.jsonl", hashes["pred"], preds)
        results = source(f"{folder}/results/results.json", hashes["result"], labels)
        # One published .jsonl file is a single JSON array of predictions.
        entries = (
            json.loads(raw)
            if raw.lstrip().startswith(b"[")
            else [json.loads(line) for line in raw.split(b"\n") if line.strip()]
        )
        counts = Counter(row["instance_id"] for row in entries)
        yield (
            name,
            {row["instance_id"]: row.get("model_patch") for row in entries},
            counts,
            json.loads(results),
        )


def prepare(lock, case):
    meta = lock["tasks"][case]
    archive = DATA / "upstream" / f"{case}.tar.gz"
    repo, revision = meta["repo"], meta["base"]
    url = f"https://codeload.github.com/{repo}/tar.gz/{revision}"
    source(url, meta["archive"], archive)
    tests = DATA / "upstream" / f"{case}.files"
    if not tests.exists():
        meta_url = f"https://api.github.com/repos/{repo}/pulls/{case}/files"
        with urllib.request.urlopen(meta_url, timeout=60) as resp:
            body = resp.read()
        if patch_digest(json.loads(body)) != meta["diff"]:
            raise ValueError(f"upstream PR changed: {case}")
        tests.write_bytes(body)
    if patch_digest(json.loads(tests.read_bytes())) != meta["diff"]:
        raise ValueError(f"local PR changed: {case}")


def patch_digest(files):
    return digest([(f["filename"], f.get("patch")) for f in files])


def unpack(case, root, *, include_tests=True):
    """Reject links and extract only ordinary files needed by this repository."""
    root.mkdir(parents=True, exist_ok=True)
    with tarfile.open(DATA / "upstream" / f"{case}.tar.gz") as archive:
        for member in archive:
            path = Path(*Path(member.name).parts[1:])
            if (
                not member.isfile()
                or not path.parts
                or ".." in path.parts
                or path.is_absolute()
                or any(
                    p.endswith(".env") or p.startswith(".env.") or p == ".git" for p in path.parts
                )
            ):
                continue
            if path.parts[0] not in {"django", "sympy", "requests", "test_requests.py", "tests"}:
                continue
            if not include_tests and ("tests" in path.parts or path.name.startswith("test_")):
                continue
            dest = root / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(archive.extractfile(member).read())


def candidates(lock, cases):
    """Preserve sample denominators, patch identity and exclusion reasons."""
    pools = {case: {} for case in cases}
    for name, rows, counts, labels in read_predictions(lock):
        for case, pool in pools.items():
            instance = lock["tasks"][case]["id"]
            patch = rows.get(instance)
            record = pool[name] = {"sha256": digest(patch.encode()) if patch else None}
            if instance in labels["resolved"]:
                record["exclusion"] = "reported_pass"
            elif any(
                instance in labels.get(k, [])
                for k in ("no_generation", "no_logs", "no_apply", "install_fail", "reset_failed")
            ):
                record["exclusion"] = "missing_or_invalid"
            elif not patch or counts[instance] != 1:
                record["exclusion"] = "empty_or_ambiguous"
            elif len(patch) > 12000:
                record["exclusion"] = "over_size_limit"
            else:
                paths = re.findall(r"^(?:\+\+\+ b/|--- a/)([^\t\n]+)", patch, re.MULTILINE)
                if (
                    not paths
                    or set(paths) - set(CASES[case])
                    or re.search(
                        r"^(?:new file|deleted file|rename |copy |old mode|new mode|GIT binary)",
                        patch,
                        re.MULTILINE,
                    )
                ):
                    record["exclusion"] = "out_of_scope"
                else:
                    record["patch"] = patch
    return pools


def apply(base, patch):
    # No model output is executed here. Validate Git's own path and mode view.
    with tempfile.TemporaryDirectory(prefix="mosaic-patch-") as tmp:
        root = Path(tmp)
        for name, text in base.items():
            if not path_ok(name):
                raise ValueError("unsafe fixture path")
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(text.encode())
        data = patch.encode()
        stat = git(root, "apply", "--no-index", "--numstat", "-z", "-", data=data)
        if not stat or any(
            line.split(b"\t", 2)[-1].decode() not in base for line in stat.split(b"\0") if line
        ):
            raise ValueError("unexpected files in diff")
        git(root, "apply", "--no-index", "--whitespace=nowarn", "-", data=data)
        if any(p.is_symlink() for p in root.rglob("*")):
            raise ValueError("unexpected link")
        tree = {p: (root / p).read_bytes().decode() for p in base}
        if tree == base:
            raise ValueError("empty tree change")
        return tree


def build_pool(case, source_dir, pool):
    base = {p: (source_dir / p).read_bytes().decode() for p in CASES[case]}
    inputs = {}
    for name, row in sorted(pool.items()):
        if "patch" not in row:
            continue
        try:
            tree = apply(base, row.pop("patch"))
        except ValueError:
            row["exclusion"] = "unapplied"
            continue
        row["tree"] = digest(tree)
        inputs[name] = tree
    return base, inputs


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases", nargs="*")
    cases = parser.parse_args().cases
    lock = manifest()
    if not set(cases) <= lock["tasks"].keys():
        parser.error("choose cases from sources.json")
    for name, *_ in read_predictions(lock, download=True):
        print(f"Verified {name}", flush=True)
    for case in cases or lock["tasks"]:
        prepare(lock, case)
        print(f"Verified {case}", flush=True)
