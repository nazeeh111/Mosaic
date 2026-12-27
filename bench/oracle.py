"""Independent native replays of upstream regression tests, without Mosaic imports."""

import ast
import importlib
import io
import json
import sys
import traceback
import unittest
from contextlib import redirect_stdout
from pathlib import Path

SYMPY = {
    "13091": {
        "core.tests.test_basic": ["test_equality"],
        "core.tests.test_numbers": [
            "test_comparisons_with_unknown_type",
            "test_NumberSymbol_comparison",
        ],
    },
    "15809": {"functions.elementary.tests.test_miscellaneous": ["test_Min", "test_Max"]},
    "20438": {
        "sets.tests.test_sets": [
            "test_Eq",
            "test_issue_19378",
            "test_ProductSet",
            "test_is_subset",
            "test_is_superset",
        ]
    },
    "14248": {
        "printing.pretty.tests.test_pretty": [
            "test_MatrixSymbol_printing",
            "test_MatrixElement_printing",
        ],
        "printing.tests.test_latex": ["test_MatrixSymbol_printing", "test_MatrixElement_printing"],
        "printing.tests.test_str": ["test_MatrixSymbol_printing", "test_MatrixElement_printing"],
        **{
            f"printing.tests.test_{k}": ["test_MatrixElement_printing"]
            for k in ("ccode", "fcode", "jscode", "julia", "octave", "rcode")
        },
    },
    "16597": {
        "core.tests.test_assumptions": ["test_infinity", "test_neg_infinity", "test_other_symbol"],
        "functions.elementary.tests.test_miscellaneous": ["test_minmax_assumptions"],
    },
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
    "12262": ["template_tests.test_custom"],
    "14534": ["forms_tests.tests.test_forms"],
    "15103": ["template_tests.filter_tests.test_json_script", "utils_tests.test_html"],
    "16429": ["utils_tests.test_timesince"],
    "16667": [
        "forms_tests.field_tests.test_datefield",
        "forms_tests.widget_tests.test_selectdatewidget",
    ],
    "14631": ["forms_tests.tests.test_forms"],
    "12406": ["model_forms.test_modelchoicefield", "model_forms.tests"],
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

        sys.path.insert(0, str(root / "tests"))
        settings.configure(
            DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
            USE_TZ=False,
            USE_L10N=False,
            SECRET_KEY="fixture",
            LANGUAGE_CODE="en-us",
            TIME_ZONE="UTC",
            INSTALLED_APPS={
                "12406": ["model_forms"],
                "12262": ["template_tests"],
                "16667": ["forms_tests"],
            }.get(case, []),
            TEMPLATES=[
                {"BACKEND": "django.template.backends.django.DjangoTemplates", "APP_DIRS": True}
            ],
        )
        django.setup()
        if case == "12406":
            from django.core.management import call_command

            call_command("migrate", run_syncdb=True, verbosity=0, interactive=False)
            from model_forms.test_modelchoicefield import ModelChoiceFieldTests
            from model_forms.tests import ModelFormBaseTest

            tests.addTest(ModelChoiceFieldTests("test_choices_radio_blank"))
            tests.addTest(ModelChoiceFieldTests("test_choices_bool_empty_label"))
            tests.addTest(ModelFormBaseTest("test_blank_foreign_key_with_radio"))
            tests.addTest(ModelFormBaseTest("test_non_blank_foreign_key_with_radio"))
            return tests
        if case == "14534":
            from forms_tests.tests.test_forms import FormsTestCase

            for name in unittest.defaultTestLoader.getTestCaseNames(FormsTestCase):
                if any(k in name for k in ("boundfield", "checkbox", "auto_id")):
                    tests.addTest(FormsTestCase(name))
            return tests
        if case == "15103":
            from utils_tests.test_html import TestUtilsHtml

            suite = importlib.import_module(DJANGO[case][0])
            tests.addTests(unittest.defaultTestLoader.loadTestsFromModule(suite))
            tests.addTest(TestUtilsHtml("test_json_script"))
            tests.addTest(TestUtilsHtml("test_json_script_without_id"))
            return tests
        if case == "14631":
            from forms_tests.tests.test_forms import FormsTestCase

            for name in unittest.defaultTestLoader.getTestCaseNames(FormsTestCase):
                if "initial" in name or "changed_data" in name or "disabled" in name:
                    tests.addTest(FormsTestCase(name))
            return tests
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


def reject_build(detail):
    print(
        json.dumps(
            {
                "passed": False,
                "executed": 0,
                "skipped": 0,
                "failed": [],
                "errors": ["build"],
                "log": detail,
            }
        )
    )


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
            reject_build(f"{source}:{exc.lineno} {exc.msg}")
            return
    stream = io.StringIO()
    try:
        with redirect_stdout(sys.stderr):
            suite = suite_for(case, root)
            if case == "20438":
                sys.setrecursionlimit(256)
            result = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
    except (ImportError, NameError, AttributeError) as exc:
        # A reviewed submission can break the package at import, before
        # a suite exists. Only record the known, reproducible failures if
        # the stack includes an editable source in this checkout.
        prefixes = {
            "14631": ("cannot import name 'BoundField'", "cannot import name 'FileField'"),
            "12406": ("name 'RadioSelect' is not defined",),
            "14248": ("cannot import name 'MatrixSymbol' from 'sympy.core'",),
            "16597": ("can't set attribute",),
        }
        locations = {root / name for name in sources}
        affected = [
            frame
            for frame in traceback.extract_tb(exc.__traceback__)
            if Path(frame.filename).resolve() in locations
        ]
        if not affected or not str(exc).startswith(prefixes.get(case, ())):
            raise
        last = affected[-1]
        reject_build(f"{Path(last.filename).name}:{last.lineno} {type(exc).__name__}: {exc}")
        return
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
