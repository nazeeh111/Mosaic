"""Standalone judge. No Mosaic, search adapter, patch loader, or source hooks.

Run inside a disposable reconstructed checkout with isolated Python.
Select individual test IDs, bypassing the public runner's label mapping.
"""

from __future__ import annotations

import contextlib
import importlib
import inspect
import io
import json
import os
import sys
import unittest
from pathlib import Path


def flat(suite):
    for t in suite:
        if isinstance(t, unittest.TestSuite):
            yield from flat(t)
        else:
            yield t


def django_suite(task):
    from zoneinfo import available_timezones

    sys.path.insert(1, str(Path.cwd() / "tests"))
    os.environ["DJANGO_SETTINGS_MODULE"] = "test_sqlite"
    os.environ["PYTZ_TZDATADIR"] = "/usr/share/zoneinfo"
    import pytz

    if not hasattr(pytz, "_all_timezones_unchecked"):
        zones = sorted(available_timezones())
        pytz._all_timezones_unchecked = pytz.all_timezones = zones
        pytz.all_timezones_set = set(zones)
    import runtests
    from django.test.runner import DiscoverRunner

    setup = getattr(runtests, "setup_run_tests", None) or runtests.setup
    parameters = inspect.signature(setup).parameters
    options = {
        "verbosity": 0,
        "start_at": None,
        "start_after": None,
        "test_labels": task["modules"],
        "parallel": 1,
    }
    setup(**{k: v for k, v in options.items() if k in parameters})
    runner = DiscoverRunner(interactive=False, verbosity=0)
    runner.setup_test_environment()
    # Some labels select several methods. Select only the full recorded IDs.
    wanted = set(task["tests"])
    all_tests = unittest.defaultTestLoader.loadTestsFromNames(task["modules"])
    tests = []
    for test in flat(all_tests):
        if isinstance(test, unittest.loader._FailedTest):
            raise TypeError(test.id())
        if test.id() in wanted:
            tests.append(test)
    dbs = {}
    if hasattr(runner, "get_databases"):
        dbs["aliases"] = runner.get_databases(unittest.TestSuite(tests))
    runner.setup_databases(**dbs)
    return tests


def algebra_suite(task):
    class Case(unittest.FunctionTestCase):
        def __init__(self, module, name):
            self.label = name
            super().__init__(getattr(module, name))

        def id(self):
            return self.label

    module = importlib.import_module(task["modules"][0])
    return [Case(module, k) for k in task["tests"]]


def grade(task):
    root = Path.cwd().resolve()
    sys.path[:0] = [str(root), task["dependencies"]]
    tests = django_suite(task) if task["case"].startswith("django__") else algebra_suite(task)
    found = [t.id() for t in tests]
    if not found or sorted(found) != sorted(task["tests"]) or len(set(found)) != len(found):
        raise ValueError("test collection mismatch")
    passed = set()
    started = []
    stopped = []

    class Record(unittest.TextTestResult):
        def startTest(self, test):
            started.append(test.id())
            super().startTest(test)

        def stopTest(self, test):
            stopped.append(test.id())
            super().stopTest(test)

        def addSuccess(self, test):
            passed.add(test.id())
            super().addSuccess(test)

    log = io.StringIO()
    result = unittest.TextTestRunner(stream=log, resultclass=Record).run(unittest.TestSuite(tests))
    failed = {getattr(test, "test_case", test).id() for test, _ in result.errors + result.failures}
    if (
        found != started
        or found != stopped
        or result.testsRun != len(found)
        or result.skipped
        or result.expectedFailures
        or result.unexpectedSuccesses
        or passed & failed
        or set(found) != passed | failed
        or bool(failed) == result.wasSuccessful()
    ):
        raise ValueError("incomplete verification\n" + log.getvalue()[-2000:])
    for path in task["paths"]:
        name = path[:-3].replace("/", ".")
        module = sys.modules.get(name)
        if (
            module is None
            or Path(module.__file__).resolve() != root / path
            or Path(module.__spec__.origin).resolve() != root / path
        ):
            raise ValueError("wrong production module")
    return {
        "passed": {k: k in passed for k in found},
        "failures": sorted(failed),
        "tail": log.getvalue()[-2000:] if failed else "",
    }


if __name__ == "__main__":
    if not sys.flags.isolated or not sys.flags.dont_write_bytecode or sys.flags.optimize:
        raise RuntimeError("need isolated Python with assertions and without bytecode writes")
    with contextlib.redirect_stdout(sys.stderr):
        observation = grade(json.load(sys.stdin))
    print(json.dumps(observation, sort_keys=True))
