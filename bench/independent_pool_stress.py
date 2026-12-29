"""Separate lifecycle and rendering diagnostics. No feedback to the recovery search."""

import argparse
import io
import itertools
import json
import re
import sys
import tempfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

DISPLAY = """import pytest

@pytest.mark.parametrize("entry", {sample!r})
def test_entry(entry):
    assert entry
"""
LEVELS = """import pytest

seen = []
@pytest.mark.parametrize("initial,first,second,logger,check", {sample!r})
def test_levels(caplog, initial, first, second, logger, check):
    if check:
        assert caplog.handler is seen.pop()
        assert caplog.handler.level == initial
    else:
        caplog.handler.setLevel(initial)
        seen.append(caplog.handler)
        caplog.set_level(first, logger)
        assert caplog.handler.level == first
        caplog.set_level(second, logger)
        assert caplog.handler.level == second
"""


def exercise(task):
    root = Path.cwd()
    sys.path[:0] = [str(root / "src"), str(root / "deps")]
    import pytest

    if Path(pytest.__file__).resolve() != root / "src/pytest/__init__.py":
        raise RuntimeError("wrong pytest")
    args = ["--color=no", "--disable-warnings", "--tb=no", "-q", "-s"]
    if task == "7205":
        lengths = (1, 3, 6, 12, 30, 38, 39, 40, 41, 42, 43, 44, 70, 115, 250, 460)
        sample = [v for n in lengths for v in ("p" * n, b"p" * n)]
        text = DISPLAY.format(sample=sample)
        args.append("--setup-show")
    else:
        sample = list(
            itertools.product((0, 7, 23, 29), (10, 20), (30, 40), (None, "sample"), (0, 1))
        )
        text = LEVELS.format(sample=sample)
    f = root / "test_values.py"
    f.write_text(text)
    records = {}

    class Log:
        def pytest_runtest_logreport(self, report):
            records.setdefault(report.nodeid, {})[report.when] = report.outcome

    stream = io.StringIO()
    with redirect_stdout(stream), redirect_stderr(stream):
        code = pytest.main([*args, str(f)], plugins=[Log()])
    if code not in (0, 1) or len(records) != len(sample):
        raise RuntimeError(stream.getvalue()[-800:])
    checks = [
        row == {"setup": "passed", "call": "passed", "teardown": "passed"}
        for row in records.values()
    ]
    if task == "7205":
        hits = re.findall(r"\b(SETUP|TEARDOWN)\s+F entry\[(.*?)\]", stream.getvalue())
        if code == 0 and [stage for stage, _ in hits] != ["SETUP", "TEARDOWN"] * len(sample):
            raise RuntimeError("missing display")
        return {"tests": checks, "display": [s for stage, s in hits]}
    if not all(checks[::2]):
        raise RuntimeError("first stage failed")
    return {"tests": checks[1::2]}


def main():
    from mosaic.workspace import digest, git

    from .evidence import require
    from .independent_pool import PYTHON, checked_command, clock, elapsed, populate, put
    from .independent_pool_inputs import inputs
    from .independent_pool_verify import load, verify

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("public", type=Path)
    parser.add_argument("patches", type=Path)
    parser.add_argument("dest", type=Path)
    opt = parser.parse_args()
    data = load(opt.public)
    verify(data)
    begin = clock()
    results = {}
    for n, files, base, positive in inputs():
        case = data["cases"][n]
        require(
            digest(base) == case["base"] and digest(positive) == case["positive"], "wrong controls"
        )
        (path,) = base
        records = results[n] = {}
        choices = {d["selected"]: d["patch"] for d in case["decisions"].values() if d["public"]}
        for key in ("head", "base", *sorted(choices)):
            t = clock()
            with tempfile.TemporaryDirectory(prefix="pytest-extra-") as td:
                root = Path(td).resolve()
                populate(root, files)
                if key == "head":
                    (root / path).write_bytes(positive[path].encode())
                elif key != "base":
                    raw = (opt.patches / f"{n}-{key}.patch").read_bytes()
                    require(digest(raw) == choices[key], "nominee")
                    git(root, "apply", "--no-index", "--whitespace=nowarn", "-", data=raw)
                    require(digest({path: (root / path).read_text()}) == key, "Git tree")
                out = checked_command(
                    [PYTHON, "-ISBbb", str(Path(__file__).resolve()), "exercise", n], root
                )
                if "display" in out:
                    out["display"] = [digest(value) for value in out["display"]]
            records[key] = {**out, "time": elapsed(t)}
            print(n, key[:9], sum(out["tests"]), len(out.get("display", [])), flush=True)
    put(
        opt.dest,
        {"public": digest(opt.public.read_bytes()), "cases": results, "total": elapsed(begin)},
    )


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "exercise":
        print(json.dumps(exercise(sys.argv[2])))
    else:
        main()
