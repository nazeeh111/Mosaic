"""Apply each frozen patch in a fresh checkout for the upstream and separate checks."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import tarfile
from pathlib import Path

from .evidence import ROOT, read, require, sha
from .native import apply_bytes, checkout, upstream_diff
from .receiver_pool import FOLDER, TASKS, interpreter, load, pin
from .relation_study import spent, timer
from .sources import CASES, DATA, prepare
from .study import atomic, patch
from .verify_fresh import read_gz
from .verify_receivers import PUBLIC, verify

SEAL = "b6e6dceef1f6ef855ad8709c1850bacd7c231697d55df8effa932b8bfde923e3"
DIFF = {
    "12489": "7a3feccaa156fa9694bdeccbf877730af640faa4085b56e887067386a1065a07",
    "14034": "80914a7e557d09b811659d710212592ee740966d7fade1390969f3abcee34896",
}
HELD = "ca3e980525c7b1b140c57435474b4d17be5a9b247faf297049c222f4a95dbf25"
PANELS = {"12489": "receiver_panel.py", "14034": "receiver_widgets.py.in"}
TESTS = {
    "12489": "sympy/combinatorics/tests/test_permutations.py",
    "14034": "tests/forms_tests/field_tests/test_multivaluefield.py",
}
FIXTURES = ROOT / "fixtures"


def invoke(root, argv):
    start = timer()
    try:
        proc = subprocess.run(
            argv,
            cwd=root,
            capture_output=True,
            timeout=900,
            check=False,
            env={"HOME": str(root), "PATH": os.defpath, "TZ": "UTC", "LANG": "C", "LC_ALL": "C"},
        )
    except subprocess.TimeoutExpired:
        return {"error": "timeout", "timing": spent(start)}
    timing = spent(start)
    try:
        result = json.loads(proc.stdout)
    except ValueError:
        result = {"error": "no response"}
    return {
        "exit": proc.returncode,
        "result": result,
        "log": sha([sha(proc.stdout), sha(proc.stderr)]),
        "timing": timing,
        "tail": proc.stderr.decode(errors="replace")[-1800:]
        if proc.returncode or result.get("passed") is False
        else "",
    }


def test_source(case, root):
    with tarfile.open(DATA / "upstream" / (case + ".tar.gz")) as src:
        dest = TESTS[case]
        member = next(m for m in src if m.name.endswith("/" + dest))
        require(member.isfile(), "not a test file")
        path = root / dest
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as f:
            f.write(src.extractfile(member).read())
    apply_bytes(root, upstream_diff(case, True))
    return sha(path.read_bytes())


def evaluate(case, base, tree, panels, py):
    start = timer()
    with checkout(case, tests=False) as root:

        def contents():
            return {p: (root / p).read_bytes().decode() for p in base}

        require(contents() == base, "changed base")
        before = test_source(case, root)
        diff = upstream_diff(case, False) if tree is None else patch(base, tree)
        if diff:
            apply_bytes(root, diff)
        current = contents()
        require(current == tree if tree is not None else current != base, "bad application")
        deps = str(DATA / "deps")
        upstream = invoke(
            root, [py, "-IB", str(FIXTURES / "receiver_upstream.py"), case, TESTS[case], deps]
        )
        record = {"tree": sha(current), "patch": sha(diff), "tests": before, "upstream": upstream}
        if panels:
            args = [str(root), deps] if case == "14034" else [deps]
            record["panel"] = invoke(root, [py, "-IB", str(FIXTURES / PANELS[case]), *args])
        require(
            sha((root / TESTS[case]).read_bytes()) == before and contents() == current,
            "source drift",
        )
    return {**record, "charge": spent(start)}


def run(case, calibrate):
    start = timer()
    data = read_gz(PUBLIC)
    require(sha(data) == SEAL, "different public selection")
    winners = verify(data)[case]["passes"]
    CASES[case] = TASKS[case]["paths"]
    prepare({"tasks": {case: {**TASKS[case], "diff": DIFF[case]}}}, case)
    info, base, inputs = load(case)
    require(data[case]["pool"] == info, "different pool")
    require(sha((FIXTURES / PANELS["14034"]).read_bytes()) == HELD, "different independent fixture")
    folder = FOLDER / case
    d = folder / "grade"
    d.mkdir(exist_ok=True)
    with interpreter(case) as py:
        version = subprocess.check_output(
            [py, "-IB", "-c", "import sys;print(sys.version.split()[0])"], text=True
        ).strip()
        require(version == info["python"], "different interpreter")
        pin(
            d / "pin.json",
            {
                "selection": SEAL,
                "revision": DIFF[case],
                "python": version,
                "files": {
                    n: sha((FIXTURES / n).read_bytes())
                    for n in ("receiver_upstream.py", PANELS[case])
                },
                "driver": sha(Path(__file__).read_bytes()),
            },
        )
        cases = [("base", base, True), ("reference", None, True)]
        if not calibrate:
            cases.extend((key, t, False) for key, t in inputs.items())
            for trial in range(2):
                for key in winners:
                    t = read(folder / "trees" / (key + ".json"))
                    require(sha(t) == key, "changed proposal")
                    cases.append((key + "-" + str(trial), t, True))
        if not (d / "setup.json").exists():
            atomic(d / "setup.json", spent(start))
        for name, tree, panels in cases:
            path = d / (name + ".json")
            if not path.exists():
                row = evaluate(case, base, tree, panels, py)
                atomic(path, row)
            row = read(path)
            if tree is not None:
                require(
                    sha(tree) == row["tree"]
                    and row["patch"] == data[case]["measurements"][row["tree"]]["patch"],
                    "wrong test subject",
                )
            result = row["upstream"].get("result", {})
            print(
                case,
                name[:9],
                result.get("executed"),
                result.get("passed"),
                result.get("exception"),
                row.get("panel", {}).get("result", {}).get("passed", "-"),
                round(row["charge"]["seconds"], 2),
                flush=True,
            )
            if name in ("reference", "base"):
                require(
                    result.get("setup") == "ok"
                    and result["passed"] == (name == "reference")
                    and not result["skipped"],
                    "control failed, inspect local receipt",
                )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("case", choices=TASKS)
    p.add_argument("--calibrate", action="store_true")
    a = p.parse_args()
    run(a.case, a.calibrate)
