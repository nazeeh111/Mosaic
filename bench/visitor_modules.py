"""Check the zero-argument tests in the three original printer modules (Python 3.9)."""

import ast
import contextlib
import importlib
import json
import sys
from pathlib import Path


def main():
    _, case, source, deps = sys.argv
    if case != "14248":
        raise ValueError("wrong case")
    sys.path[:0] = [source, deps]
    results = {}
    with contextlib.redirect_stdout(sys.stderr):
        for name in (
            "sympy.printing.pretty.tests.test_pretty",
            "sympy.printing.tests.test_str",
            "sympy.printing.tests.test_latex",
        ):
            mod = importlib.import_module(name)
            path = Path(mod.__file__).resolve()
            if Path(source).resolve() not in path.parents:
                raise ValueError("wrong source checkout")
            for node in ast.parse(path.read_bytes()).body:
                if not isinstance(node, ast.FunctionDef) or not node.name.startswith("test_"):
                    continue
                key = name + "." + node.name
                if key in results:
                    raise ValueError("ambiguous test")
                if node.decorator_list:
                    if not all(
                        isinstance(x, ast.Name) and x.id == "XFAIL" for x in node.decorator_list
                    ):
                        raise ValueError("unhandled decorator")
                    results[key] = "excluded-XFAIL"
                    continue
                try:
                    getattr(mod, node.name)()
                    results[key] = "passed"
                except Exception as exc:  # noqa: BLE001 - preserve the exact failed method
                    results[key] = type(exc).__name__
    print(json.dumps(results, sort_keys=True))


if __name__ == "__main__":
    main()
