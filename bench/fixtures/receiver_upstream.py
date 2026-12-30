"""Run two historical upstream test files without importing the search code."""

import contextlib
import importlib.util
import io
import json
import sys
import unittest
from pathlib import Path


def suite(case, source):
    if case == "14034":
        import django
        from django.conf import settings

        settings.configure(
            DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
            INSTALLED_APPS=[],
            USE_TZ=False,
            TIME_ZONE="UTC",
            USE_I18N=False,
            SECRET_KEY="fixture",
            TEMPLATES=[
                {"BACKEND": "django.template.backends.django.DjangoTemplates", "APP_DIRS": True}
            ],
        )
        django.setup()
    spec = importlib.util.spec_from_file_location("historical", source)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    if case == "14034":
        return unittest.defaultTestLoader.loadTestsFromModule(module)
    names = [n for n in vars(module) if n.startswith("test_")]
    # The regression changes a global. Run it last to isolate a failed assertion.
    names.sort(key=lambda name: name == "test_Permutation_subclassing")
    return unittest.TestSuite(unittest.FunctionTestCase(getattr(module, n)) for n in names)


def main():
    case, source, deps = sys.argv[1:]
    sys.path[:0] = [str(Path.cwd()), deps]
    stream = io.StringIO()
    try:
        with contextlib.redirect_stdout(sys.stderr):
            tests = suite(case, source)
            result = unittest.TextTestRunner(stream=stream, verbosity=2).run(tests)
    except Exception as exc:
        print(json.dumps({"setup": "error", "exception": type(exc).__name__}))
        raise
    print(
        json.dumps(
            {
                "setup": "ok",
                "executed": result.testsRun,
                "failed": [t.id() for t, _ in result.failures],
                "errors": [t.id() for t, _ in result.errors],
                "skipped": [t.id() for t, _ in result.skipped],
                "passed": result.wasSuccessful() and not result.skipped,
            },
            sort_keys=True,
        )
    )
    if not result.wasSuccessful():
        print(stream.getvalue(), file=sys.stderr)


if __name__ == "__main__":
    main()
