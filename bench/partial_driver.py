"""Run actual Django test methods against a private SQLite database."""

import contextlib
import inspect
import json
import os
import sys
import unittest
from pathlib import Path
from zoneinfo import available_timezones

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bench.partition_driver import run_suite
from mosaic.unittest_probe import Coverage

sys.path.pop(0)


def exercise(request):
    root = Path.cwd()
    sys.path[:0] = [str(root), str(root / "tests"), request["dependencies"]]
    os.environ["DJANGO_SETTINGS_MODULE"] = "test_sqlite"
    os.environ["PYTZ_TZDATADIR"] = "/usr/share/zoneinfo"
    import pytz

    if not hasattr(pytz, "_all_timezones_unchecked"):
        zones = sorted(available_timezones())
        pytz._all_timezones_unchecked = zones
        pytz.all_timezones = zones
        pytz.all_timezones_set = set(zones)
    import runtests
    from django.test.runner import DiscoverRunner

    modules = request["modules"]
    setup = getattr(runtests, "setup_run_tests", None) or runtests.setup
    options = {
        "verbosity": 0,
        "start_at": None,
        "start_after": None,
        "test_labels": modules,
        "parallel": 1,
    }
    setup(**{k: v for k, v in options.items() if k in inspect.signature(setup).parameters})
    runner = DiscoverRunner(interactive=False, verbosity=0)
    runner.setup_test_environment()
    tests = unittest.defaultTestLoader.loadTestsFromNames(modules)

    def before(selected):
        config = {}
        if hasattr(runner, "get_databases"):
            config["aliases"] = runner.get_databases(unittest.TestSuite(selected))
        runner.setup_databases(**config)

    profile = Coverage(root, request["coverage"]) if "coverage" in request else None
    return run_suite(request, tests, profile, before)


if __name__ == "__main__":
    with contextlib.redirect_stdout(sys.stderr):
        result = exercise(json.load(sys.stdin))
    print(json.dumps(result, sort_keys=True))
