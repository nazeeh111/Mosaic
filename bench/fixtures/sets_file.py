"""Run every test function defined by the patched upstream test_sets module."""

import ast
import contextlib
import json
import sys
import traceback
from pathlib import Path


def measure(root, deps):
    sys.path[:0] = [str(root), str(deps)]
    from sympy.sets.tests import test_sets
    from sympy.testing.pytest import Skipped, XFail, XPass

    path = root / "sympy/sets/tests/test_sets.py"
    if Path(test_sets.__file__).resolve() != path:
        raise ValueError("wrong test module")
    functions = [
        n.name
        for n in ast.parse(path.read_bytes()).body
        if isinstance(n, ast.FunctionDef) and n.name.startswith("test_")
    ]
    if not functions or len(set(functions)) != len(functions):
        raise ValueError("empty or ambiguous test list")
    out = {}
    for name in functions:
        try:
            getattr(test_sets, name)()
        except (XFail, XPass, Skipped) as exc:
            out[name] = type(exc).__name__
        except Exception as exc:  # noqa: BLE001 - report every test that raises
            traceback.print_exc()
            out[name] = "failure:" + type(exc).__name__
        else:
            out[name] = "pass"
    return out


if __name__ == "__main__":
    with contextlib.redirect_stdout(sys.stderr):
        observations = measure(*map(Path, sys.argv[1:]))
    print(json.dumps(observations, sort_keys=True))
