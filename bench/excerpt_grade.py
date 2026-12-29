"""Grade the already sealed SymPy programs and identify any changed expectations."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path

from mosaic.workspace import git

from .capture_excerpt import HERE, ID, NAMES, PATH, REV, SOURCE, TAR, cli
from .evidence import read, require, sha
from .excerpt_compare import FILE, verify, verify_bytes
from .fixtures.substitution_gate import NAMES as CHECKS
from .fragment_screen import elapsed, now
from .sources import DATA, source
from .study import atomic
from .traces import PUBLIC

UPSTREAM = "ec61d9dbc8142121e3224b2c359a27925206ab1f"
NEW = "0944825cd8e2cd933db981c86c7703ad32a95b56c6317c313f64f473426ba417"
TEST = "sympy/sets/tests/test_conditionset.py"
TEST_SHA = "7c730aac208f435371d672764daf9bb3fbfedb02d54142178f5483bb126e9f5e"
MAPPING = "0ab23b3d1ca0e3159f2cc2b001e7b0084e0a641d13f86bdf37b60e9d75514069"
GATE = HERE / "fixtures/substitution_gate.py"


def inputs(root):
    data = root / "reference"
    target = source(
        f"https://raw.githubusercontent.com/sympy/sympy/{UPSTREAM}/{PATH}", NEW, data / PATH
    )
    source(
        f"https://raw.githubusercontent.com/sympy/sympy/{UPSTREAM}/{TEST}", TEST_SHA, data / TEST
    )
    raw = source(
        f"{PUBLIC}/logs/{ID}/report.json",
        MAPPING,
        DATA / "regression-states" / "verified" / (ID + ".json"),
    )
    counts = json.loads(raw)[ID]["tests_status"]
    require(
        counts["FAIL_TO_PASS"]["failure"] == ["test_subs_CondSet"]
        and set(counts["PASS_TO_PASS"]["success"]) == set(CHECKS) - {"test_subs_CondSet"},
        "different test mapping",
    )
    require(sha((root / "source.tar.gz").read_bytes()) == TAR, "different source")
    with tarfile.open(root / "source.tar.gz") as tar:
        old = tar.extractfile("sympy-" + REV + "/" + TEST).read()
    previous = data / "old_tests.py"
    if not previous.exists():
        with previous.open("xb") as f:
            f.write(old)
    require(previous.read_bytes() == old, "original test drift")
    return target.decode()


def versions(root):
    sealed = read(root / "sealed.json" if (root / "sealed.json").exists() else FILE)
    verify(sealed)
    public = sealed["excerpt"]
    report_path = root / "excerpt/state/results" / public["report"][:20] / "report.json"
    report = read(report_path)
    require(
        sha(report) == public["report"] and report["tree"] == public["projection"], "new candidate"
    )
    base = (root / "repo" / PATH).read_text()
    require(sha(base.encode()) == SOURCE, "wrong base")
    trace = read(DATA / "new/19495.traj.json")
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        dest = folder / PATH
        dest.parent.mkdir(parents=True)

        def apply(patch):
            dest.write_text(base)
            git(folder, "apply", "--no-index", "--whitespace=nowarn", "-", data=patch)
            return dest.read_text()

        submitted = apply(trace["info"]["submission"].encode())
        recovered = apply((report_path.parent / "solution.patch").read_bytes())
    require(
        verify_bytes(base, submitted) == recovered
        and sha({PATH: submitted}) == public["submission"]
        and sha({PATH: recovered}) == public["projection"],
        "wrong proposal",
    )
    return report_path, {
        "base": base,
        "terminal": submitted,
        "candidate": recovered,
        "reference": inputs(root),
    }


def spec(root):
    task = read(root / "public.json")
    argv = task["probe"]["argv"]
    require(
        sha(Path(argv[-2]).read_bytes()) == read(root / "setup.json")["dependencies"],
        "dependency drift",
    )
    return {
        **task,
        "probe": {"argv": [*argv[:-1], str(GATE), str(root / "reference" / TEST)], "names": CHECKS},
    }


def run(root, text, argv):
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work / PATH).parent.mkdir(parents=True)
        (work / PATH).write_text(text)
        for name in ("load_version.py", "substitution.py"):
            require(
                (root / "repo" / name).read_bytes() == (HERE / "fixtures" / name).read_bytes(),
                "loader drift",
            )
            shutil.copyfile(HERE / "fixtures" / name, work / name)
        start = now()
        proc = subprocess.run(
            argv,
            cwd=work,
            env={"PATH": os.environ["PATH"], "HOME": tmp, "TZ": "UTC", "LANG": "en_US.UTF-8"},
            capture_output=True,
            timeout=300,
            check=False,
        )
        cost = elapsed(start)
        require(not proc.returncode, f"failed test process: {proc.stderr[-650:]!r}")
        return {"checks": json.loads(proc.stdout), "cost": cost, "tree": sha({PATH: text})}


def controls(root):
    _, programs = versions(root)
    public = read(root / "public.json")["probe"]["argv"]
    test = spec(root)["probe"]["argv"]
    for name, argv in [("public", public), ("acceptance", test)]:
        file = root / "reference" / (name + ".json")
        if file.exists():
            result = read(file)
        else:
            result = run(root, programs["reference"], argv)
            atomic(file, result)
        require(
            result["tree"] == sha({PATH: programs["reference"]})
            and set(result["checks"]) == set(NAMES if name == "public" else CHECKS)
            and all(result["checks"].values()),
            "upstream control",
        )
        print(name, result, flush=True)


def grade(root):
    controls(root)
    path, _ = versions(root)
    gate = root / "gate.json"
    atomic(gate, spec(root))
    result = cli(root / "excerpt/state", "certify", "certify", path, "--gate", gate, allowed=(0, 1))
    print(
        "grade",
        result["status"],
        result.get("excerpt_match"),
        result["new_over_failed_pool"],
        flush=True,
    )


def previous(root):
    _, programs = versions(root)
    test = spec(root)["probe"]["argv"]
    for name, text in programs.items():
        file = root / "reference" / ("prior-" + name + ".json")
        if file.exists():
            result = read(file)
        else:
            result = run(root, text, [*test[:-1], str(root / "reference/old_tests.py")])
            atomic(file, result)
        require(result["tree"] == sha({PATH: text}), "earlier control drift")
        print(name, result, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["prepare", "controls", "grade", "previous"])
    parser.add_argument("--out", type=Path, default=DATA / "conditions")
    args = parser.parse_args()
    {"prepare": inputs, "controls": controls, "grade": grade, "previous": previous}[args.stage](
        args.out.resolve()
    )
