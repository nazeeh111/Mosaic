"""Independent native replays of upstream regression tests, without Mosaic imports."""

import ast
import importlib
import io
import json
import sys
import unittest
from pathlib import Path

SYMPY = {
    "13798": {"printing.tests.test_latex": ["test_latex_basic"]},
    "15875": {"core.tests.test_arit": ["test_Add_is_zero"]},
    "18211": {"core.tests.test_relational": ["test_issue_18188"]},
    "19783": {
        "physics.quantum.tests.test_dagger": ["test_scalars", "test_matrix", "test_dagger_mul"],
        "physics.quantum.tests.test_operator": [
            "test_identity",
            "test_operator",
            "test_operator_dagger",
        ],
    },
    "14531": {
        "printing.tests.test_python": ["test_python_relational"],
        "printing.tests.test_str": ["test_Rational"],
    },
    "17139": {
        "simplify.tests.test_fu": ["test__TR56", "test_TR5"],
        "simplify.tests.test_simplify": ["test_issue_17137"],
    },
    "17655": {"geometry.tests.test_point": ["test_point", "test_point3D"]},
}
DJANGO = {
    "14315": ["backends.base.test_client", "dbshell.test_postgresql"],
    "10999": ["utils_tests.test_dateparse"],
    "11206": ["utils_tests.test_numberformat"],
}


def requests_tests(case, root):
    import requests
    from requests.exceptions import InvalidURL

    # Only use local preparation. Never transmit an HTTP request.
    if case == "5414":
        tree = ast.parse((root / "tests/test_requests.py").read_bytes())
        node = next(
            n
            for n in ast.walk(tree)
            if isinstance(n, ast.FunctionDef) and n.name == "test_invalid_url"
        )
        urls = [
            n.value
            for n in ast.walk(node.decorator_list[0])
            if isinstance(n, ast.Constant)
            and isinstance(n.value, str)
            and "example.com" in n.value
            and n.value.startswith(("http://.", "http://*"))
        ]
        assert len(urls) == 2

        def invalid(url):
            with unittest.TestCase().assertRaises(InvalidURL):
                requests.Request("GET", url).prepare()

        return [unittest.FunctionTestCase(lambda u=u: invalid(u), description=u) for u in urls]
    # Execute the exact upstream method and its URL builder without importing
    # unrelated HTTP fixtures or their optional test dependencies.
    method = (
        "test_no_content_length"
        if case == "1142"
        else "test_headers_on_session_with_None_are_not_sent"
    )
    tree = ast.parse((root / "test_requests.py").read_bytes())
    func = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == method)
    assert not func.decorator_list
    env = {"requests": requests, "httpbin": lambda *parts: "http://example.org/" + "/".join(parts)}
    exec(compile(ast.Module(body=[func], type_ignores=[]), "test_requests.py", "exec"), env)  # noqa: S102 - selected pinned test only
    return [unittest.FunctionTestCase(lambda: env[method](unittest.TestCase()), description=method)]


def suite_for(case, root):
    tests = unittest.TestSuite()
    if case in DJANGO:
        import django
        from django.conf import settings

        settings.configure(
            DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
            USE_TZ=False,
            USE_L10N=False,
            SECRET_KEY="fixture",
            LANGUAGE_CODE="en-us",
            TIME_ZONE="UTC",
            INSTALLED_APPS=[],
        )
        django.setup()
        sys.path.insert(0, str(root / "tests"))
        for module in DJANGO[case]:
            tests.addTests(
                unittest.defaultTestLoader.loadTestsFromModule(importlib.import_module(module))
            )
    elif case in SYMPY:
        for name, functions in SYMPY[case].items():
            module = importlib.import_module("sympy." + name)
            for fn in functions:
                tests.addTest(unittest.FunctionTestCase(getattr(module, fn)))
    else:
        tests.addTests(requests_tests(case, root))
    return tests


def main():
    case, directory, deps, *sources = sys.argv[1:]
    root = Path(directory).resolve()
    sys.path[:0] = [str(root), str(Path(deps).resolve())]
    # An uncompilable submission cannot import its API. Record a build
    # failure separately. Dependency and harness failures still abort.
    for source in sources:
        try:
            compile((root / source).read_bytes(), source, "exec")
        except SyntaxError as exc:
            print(
                json.dumps(
                    {
                        "passed": False,
                        "executed": 0,
                        "skipped": 0,
                        "failed": [],
                        "errors": ["build"],
                        "log": f"{source}:{exc.lineno} {exc.msg}",
                    }
                )
            )
            return
    suite = suite_for(case, root)
    stream = io.StringIO()
    result = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
    count = result.testsRun - len(result.skipped)
    print(
        json.dumps(
            {
                "passed": count > 0 and result.wasSuccessful(),
                "executed": count,
                "skipped": len(result.skipped),
                "failed": [t.id() for t, _ in result.failures],
                "errors": [t.id() for t, _ in result.errors],
                "log": stream.getvalue()[-2400:],
            }
        )
    )


if __name__ == "__main__":
    main()
