"""Independent upstream grade, reconstructed from the sealed public identities."""

from __future__ import annotations

import argparse
import subprocess
import tarfile
import tempfile
from pathlib import Path

from mosaic.workspace import digest, git

from .evidence import require
from .independent_pool import (
    PYTHON,
    checked_command,
    clock,
    difference,
    elapsed,
    get,
    populate,
    put,
)
from .independent_pool_inputs import LOCK, ROOT, inputs, roster
from .independent_pool_replay import repeat
from .independent_pool_verify import load, verify
from .sources import source

CHECK = Path(__file__).with_name("independent_pool_pytest.py").resolve()
TESTS = {
    "7205": (
        "testing/test_setuponly.py",
        "29d0f4e35472ce3d7a1db861700d320942e1548cff3e3f5b365afe1276b46569",
    ),
    "7571": (
        "testing/logging/test_fixture.py",
        "aac4fed93b23f94d651e31293c4c7295b8d0ee30deeacdef3374c81c1bd1aefd",
    ),
}


def suite(n, old=False):
    name, checksum = TESTS[n]
    meta = LOCK["cases"][n]
    url = f"https://raw.githubusercontent.com/pytest-dev/pytest/{meta['head']}/{name}"
    tests = {name: source(url, checksum, ROOT / "assets" / f"{n}-upstream-tests.py")}
    with tarfile.open(ROOT / "assets" / (n + ".tgz")) as archive:
        for m in archive:
            key = m.name.partition("/")[2]
            if m.isfile() and (key == "testing/conftest.py" or (old and key == name)):
                tests[key] = archive.extractfile(m).read()
    require(len(tests) == 2 and old == (digest(tests[name]) != checksum), "test fixture")
    return tests


def grade(n, tree, files, tests):
    start = clock()
    path = LOCK["cases"][n]["file"]
    patch = difference({path: files[path].decode()}, tree)
    with tempfile.TemporaryDirectory(prefix="pytest-suite-") as tmp:
        root = Path(tmp).resolve()
        populate(root, files | tests)
        if patch:
            git(root, "apply", "--no-index", "--whitespace=nowarn", "-", data=patch)
        require((root / path).read_text() == tree[path], "wrong patch")
        result = checked_command([PYTHON, "-ISB", str(CHECK), TESTS[n][0], path], root)
        require(
            (root / path).read_text() == tree[path]
            and all((root / p).read_bytes() == v for p, v in tests.items()),
            "code or test changed",
        )
    if "log" in result:
        log = result.pop("log")
        if result.get("failed"):
            print(n, digest(tree)[:8], result["failed"][:3], log[-450:], flush=True)
        result["log_digest"] = digest(log)
    return {**result, "time": elapsed(start), "patch": digest(patch)}


def run(public, folder, dest):
    start = clock()
    record = load(public)
    verify(record)
    cases = roster()
    folder.mkdir(parents=True, exist_ok=True)
    py = subprocess.check_output(
        [PYTHON, "-ISB", "-c", "import sys;print(sys.version)"], text=True
    ).strip()
    require(py == record["python"], "grade interpreter changed")
    reports = {}
    public_id = digest(public.read_bytes())

    def measure(n, role, tree, files, tests):
        key = digest(tree)
        fingerprint = digest(
            [
                public_id,
                n,
                role,
                key,
                digest(CHECK.read_bytes()),
                digest(Path(__file__).read_bytes()),
                {p: digest(b) for p, b in tests.items()},
                py,
            ]
        )
        cache = folder / f"{n}-{role}-{key}.json.gz"
        if cache.exists():
            item = get(cache)
            row = item["result"]
            require(item["id"] == digest([fingerprint, row]), "grade cache mismatch")
        else:
            row = grade(n, tree, files, tests)
            put(cache, {"id": digest([fingerprint, row]), "result": row})
        print(n, role, key[:8], row["passed"], len(row.get("names", [])), row["time"], flush=True)
        return row

    for n, files, base, positive in inputs():
        require(
            base == cases[n]["base"] and positive == cases[n]["positive"], "calibration identity"
        )
        tests = suite(n)
        neg = measure(n, "base", base, files, tests)
        pos = measure(n, "control", positive, files, tests)
        require(
            not neg["passed"] and pos["passed"] and neg.get("names") == pos["names"],
            "native controls",
        )
        reports[n] = {"base": neg, "control": pos}
    if not dest:
        return
    start_rebuild = clock()
    material = list(repeat(record))
    rebuild = elapsed(start_rebuild)
    for n, files, trees, patches in material:
        report = reports[n]
        tests = suite(n)
        report["originals"] = {
            k: measure(n, "input", trees[k], files, tests) for k in cases[n]["inputs"]
        }
        winners = sorted(
            {d["selected"] for d in record["cases"][n]["decisions"].values() if d["public"]}
        )
        report["nominations"] = {
            k: [measure(n, f"repeat{i}", trees[k], files, tests) for i in range(2)] for k in winners
        }
    put(
        dest,
        {
            "public": public_id,
            "tests": TESTS,
            "cases": reports,
            "rebuild": rebuild,
            "total": elapsed(start),
        },
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("public", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--grade", type=Path, help="grade frozen nominations after controls")
    args = parser.parse_args()
    run(args.public, args.folder, args.grade)
