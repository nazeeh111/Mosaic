"""Check the first gain and loss against current and adaptive on pinned upstream tests."""

from __future__ import annotations

import argparse
import io
import json
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

from .evidence import require, sha
from .learned_order_check import PRIVATE, load, reconstruct, summary
from .learned_order_inputs import PINS, Transfer
from .sources import DATA, source

HERE = Path(__file__).resolve().parent
METHODS = ("votes", "current", "adaptive")
ARCHIVES = {
    "convertdate": (
        "fitnr/convertdate/tar.gz/94616bd70e6beb582067d5ecd107cde41b52631c",
        "d00e6af5d9bdb1fdc8275188ff8850372870583d2c1fbe1474d1984b49949215",
        "src/convertdate/julian.py",
        8,
        1461,
        "src/convertdate/gregorian src/convertdate/utils tests/__init__ tests/test_julian",
    ),
    "qrcode": (
        "lincolnloop/python-qrcode/tar.gz/456b01d41f16e0cfb0f70c687848e276b78c3e8a",
        "5eb9d6166e6ed6c19905ff1057e7b0d78b3e694d2c8a340a0f7ff18d39c0f388",
        "qrcode/util.py",
        29,
        528,
        (
            "qrcode/__init__ qrcode/base qrcode/constants qrcode/exceptions qrcode/LUT qrcode/main "
            "qrcode/compat/__init__ qrcode/compat/png qrcode/image/__init__ qrcode/image/base "
            "qrcode/image/pure qrcode/image/styles/__init__ qrcode/image/styles/moduledrawers/__init__ "
            "qrcode/image/styles/moduledrawers/base qrcode/tests/__init__ qrcode/tests/consts "
            "qrcode/tests/test_qrcode"
        ),
    ),
}


def contrasts(public, grades):
    summary(public, grades)
    checks = iter(grades["rows"])
    found = {}
    for group in public["cases"]:
        for job in group["jobs"]:
            if job["status"] != "searched":
                continue
            check = next(checks)
            if job["methods"]["select"]["answer"] is not None:
                continue
            won, current, adaptive = (
                check["methods"][m].get("hidden") == [PRIVATE, PRIVATE] for m in METHODS
            )
            if won != current == adaptive:
                found.setdefault(won, (job, check))
    require(set(found) == {True, False}, "expected both contrasts")
    return [found[True], found[False]]


def files(name):
    url, digest, target, _, _, modules = ARCHIVES[name]
    path = DATA / "learned_order" / f"{name}.tar.gz"
    raw = source("https://codeload.github.com/" + url, digest, path)
    out = {}
    needed = {target, *(s + ".py" for s in modules.split())}
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as archive:
        for member in archive:
            key = member.name.partition("/")[2]
            if key in needed:
                require(member.isfile() and key not in out, "unexpected package layout")
                out[key] = archive.extractfile(member).read()
    require(set(out) == needed and sha(out[target]) == PINS[name]["sha256"], "package version")
    return out


def execute(python, name, root):
    cp = subprocess.run(
        [python, "-I", "-B", HERE / "learned_order_native.py", name],
        cwd=root,
        check=False,
        env={"PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1", "LANG": "C.UTF-8"},
        capture_output=True,
        text=True,
        timeout=180,
    )
    require(cp.returncode == 0, (cp.stdout + cp.stderr)[-1000:])
    result = json.loads(cp.stdout.splitlines()[-1])
    _, _, _, tests, cases, _ = ARCHIVES[name]
    require(sum(result.get(k, 0) for k in ("passed", "failed")) == tests, "missing tests")
    require(sum(result.values()) == tests + cases, "missing independent examples")
    return result


def compare(python, job, check):
    name, seed = job["name"], job["seed"]
    k = Transfer(name)
    masks, render = reconstruct(k, job)
    require(masks == list(dict(job["methods"]["select"]["trace"])), "different workers")
    decisions = {}
    for method in METHODS:
        row = job["methods"][method]
        answer = row["answer"]
        if answer is None:
            decisions[method] = {"witness": check["methods"][method]["witness"][0]}
        else:
            require(sha(render(answer)) == row["hash"], "different program")
            decisions[method] = {"answer": answer}
    target = ARCHIVES[name][2]
    contents = files(name)
    original = contents.pop(target).decode()
    require(original.count(k.text) == 1 and sha(k.text) == check["reference"], "source mismatch")
    chosen = [next(iter(v.values())) for v in decisions.values()]
    variants = dict.fromkeys(["reference", *masks, *chosen])
    with tempfile.TemporaryDirectory(prefix="mosaic-package-") as dest:
        root = Path(dest)
        for key, content in contents.items():
            path = root / key.removeprefix("src/")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        for m in variants:
            text = k.text if m == "reference" else render(m)
            (root / target.removeprefix("src/")).write_bytes(
                original.replace(k.text, text).encode()
            )
            result = execute(python, name, root)
            if m in chosen:
                require(result == execute(python, name, root), "unstable package checks")
            variants[m] = result
            print(name, seed, m, result, flush=True, file=sys.stderr)
    require(set(variants["reference"]) == {"passed", "agree"}, "reference control failed")
    return {
        "name": name,
        "seed": seed,
        "inputs": masks,
        "decisions": decisions,
        "results": variants,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pytest-python", type=Path, default=Path(sys.executable))
    argv = parser.parse_args()
    public, grade = (
        load(HERE / "results" / f"learned-order-{part}.json.gz") for part in ("public", "grade")
    )
    selected = contrasts(public, grade)
    results = [compare(argv.pytest_python.absolute(), *case) for case in selected]
    print(json.dumps(results, indent=2))
