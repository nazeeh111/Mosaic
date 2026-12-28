"""Isolated public or acceptance checks for the controlled package experiment."""

from __future__ import annotations

import datetime as dt
import importlib
import json
import os
import subprocess
import sys
import xml.etree.ElementTree as xml
from collections import Counter
from pathlib import Path

MAX = 10_000


def compare(reference, actual):
    if actual == reference:
        return 0
    if type(actual) is not type(reference):
        return MAX
    if isinstance(actual, (float, int)):
        return max(1, round(MAX * abs(actual - reference) / (1 + abs(actual) + abs(reference))))
    length = max(len(actual), len(reference))
    if isinstance(actual, list):
        total = sum(compare(u, v) for u, v in zip(reference, actual))
        return max(1, round((total + MAX * abs(len(actual) - len(reference))) / length))
    shared = sum((Counter(reference) & Counter(actual)).values())
    exact = sum(u == v for u, v in zip(reference, actual))
    return max(1, MAX - round(MAX * (shared + exact) / (2 * length)))


def measure(fn, case, args, want):
    try:
        if case == "batches":
            result = list(fn(tuple(args[0]), args[1]))
        else:
            result = fn(*args)
    except (ArithmeticError, TypeError, ValueError, IndexError, AttributeError, KeyError) as exc:
        return ["error", type(exc).__name__] == want, MAX
    passed = want == ["value", result]
    if passed or want[0] != "value":
        return passed, 0 if passed else MAX
    if case == "easter":
        return False, min(MAX, abs((result - want[1]).days) * 10 + 1)
    return False, compare(want[1], result)


def upstream(test):
    # Run in a fresh process with the fixture packages ahead of installed ones.
    env = {
        **os.environ,
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
        "PYTHONPATH": os.pathsep.join([str(Path.cwd() / "src"), str(Path.cwd())]),
    }
    proc = subprocess.run(
        [
            sys.executable,
            "-B",
            "-m",
            "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
            "--junitxml=results.xml",
            test,
        ],
        env=env,
        capture_output=True,
        check=False,
    )
    if proc.returncode not in (0, 1) or not Path("results.xml").exists():
        raise RuntimeError(proc.stdout[-350:] + proc.stderr[-350:])
    suite = xml.parse("results.xml").getroot()
    rows = suite.findall(".//testcase")
    if not rows or any(
        row.find("skipped") is not None or row.find("error") is not None for row in rows
    ):
        raise ValueError("skipped or broken upstream case")
    errors = sum(row.find("failure") is not None for row in rows)
    if bool(errors) != bool(proc.returncode):
        raise ValueError("inconsistent pytest results")
    return len(rows), errors


def main(stage):
    gate = stage == "gate"
    cases = json.loads(Path("extra.json" if gate else "public.json").read_bytes())
    sys.path[:0] = [str(Path.cwd() / "src"), str(Path.cwd())]
    mod = importlib.import_module(cases["module"])
    if Path(mod.__file__).resolve() != Path(cases["path"]).resolve():
        raise ValueError("wrong module")
    fn = getattr(mod, cases["method"])
    checks = {}
    gaps = {}
    for j, (args, expected) in enumerate(cases["rows"]):
        if cases["name"] == "easter" and expected[0] == "value":
            expected[1] = dt.date.fromisoformat(expected[1])
        checks[str(j)], gaps[str(j)] = measure(fn, cases["name"], args, expected)
    if gate:
        n, failed = upstream(cases["test"])
        if n != cases["count"]:
            raise ValueError(f"expected {cases['count']} tests, got {n}")
        return {"differential": all(checks.values()), "upstream": not failed}
    if stage == "distance":
        return {"checks": checks, "distance": gaps}
    return checks


if __name__ == "__main__":
    print(json.dumps(main(sys.argv[1])))
