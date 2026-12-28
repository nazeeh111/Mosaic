"""One SQLite-backed Django observation. No patch search or reference implementation."""

from __future__ import annotations

import io
import json
import os
import sys
import unittest
import warnings
from contextlib import redirect_stdout
from pathlib import Path

MODULES = {
    "11885": "delete.tests",
    "14170": "db_functions.datetime.test_extract_trunc",
    "16560": "constraints.tests",
    "16950": "model_formsets.test_uuid",
}


def flatten(suite):
    for t in suite:
        if isinstance(t, unittest.TestSuite):
            yield from flatten(t)
        else:
            yield t


def names(test):
    full = test.id()
    cls, _, method = full.rpartition(".")
    return {str(test), f"{method} ({cls})", f"{method} ({full})", test.shortDescription()}


def main():
    request = json.load(sys.stdin)
    root = Path.cwd()
    profile = None
    if "coverage" in request:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        from mosaic.unittest_probe import Coverage

        sys.path.pop(0)
        profile = Coverage(root, request["coverage"])
    if "sites" in request:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        from bench.partition import Profile, Region

        sys.path.pop(0)
        profile = Profile(root, [Region(**r) for r in request["sites"]], request["side"])
    sys.path[:0] = [str(root), str(root / "tests"), request["dependencies"]]
    if request["case"] == "14170":
        os.environ["PYTZ_TZDATADIR"] = "/usr/share/zoneinfo"
        from zoneinfo import available_timezones

        import pytz

        # The pinned source archive lacks the generated zone-name index.
        # Resolve it from the same OS tzdb used to read the transition files.
        if not hasattr(pytz, "_all_timezones_unchecked"):
            zones = sorted(available_timezones())
            pytz._all_timezones_unchecked = zones
            pytz.all_timezones = zones
            pytz.all_timezones_set = set(zones)
    import django
    from django.conf import settings

    module = MODULES[request["case"]]
    app = module.partition(".")[0]
    settings.configure(
        SECRET_KEY="local",
        DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
        INSTALLED_APPS=[app],
        DEFAULT_AUTO_FIELD="django.db.models.AutoField",
        USE_TZ=False,
        USE_L10N=False,
        LANGUAGE_CODE="en-us",
        TIME_ZONE="America/Chicago",
        TEMPLATES=[
            {"BACKEND": "django.template.backends.django.DjangoTemplates", "APP_DIRS": True}
        ],
    )
    django.setup()
    if request["case"] == "16560":
        from django.utils.deprecation import RemovedInDjango60Warning

        warnings.simplefilter("error", RemovedInDjango60Warning)
    from django.db import connection
    from django.test.utils import setup_test_environment

    setup_test_environment()
    connection.creation.create_test_db(verbosity=0, autoclobber=True)
    suite = unittest.defaultTestLoader.loadTestsFromName(module)
    return run_suite(request, suite, profile)


def run_suite(request, suite, profile, before=None):
    requested = set(request["names"])
    found = {}
    selected = []
    for t in flatten(suite):
        if isinstance(t, unittest.loader._FailedTest):
            getattr(t, t._testMethodName)()
        matches = names(t) & requested
        if matches:
            if len(matches) != 1 or t.id() in found:
                raise ValueError("ambiguous label")
            found[t.id()] = matches.pop()
            selected.append(t)
    missing = requested - set(found.values())
    if missing:
        raise ValueError(f"unmapped checks: {sorted(missing)[:4]}")

    if before:
        before(selected)

    started = set()

    class Results(unittest.TextTestResult):
        def startTest(self, test):
            started.add(test.id())
            if profile is not None:
                self.active = profile.test(
                    sorted(found).index(test.id()) if "coverage" in request else test.id()
                )
                self.active.__enter__()
            super().startTest(test)

        def stopTest(self, test):
            if profile is not None:
                self.active.__exit__(None, None, None)
            super().stopTest(test)

    stream = io.StringIO()
    result = unittest.TextTestRunner(stream=stream, verbosity=2, resultclass=Results).run(
        unittest.TestSuite(selected)
    )
    if result.testsRun != len(started) or result.unexpectedSuccesses or result.expectedFailures:
        raise ValueError(stream.getvalue()[-1000:])
    failures = {getattr(t, "test_case", t).id() for t, _ in result.failures + result.errors}
    skipped = set()
    classes = {}
    for test, _ in result.skipped:
        name = test.id()
        if name in started:
            skipped.add(name)
            continue
        # unittest reports SkipTest from setUpClass once for the class.
        # Never infer an individual result merely from an absent method.
        members = sorted(key for key in found if name == f"setUpClass ({key.rpartition('.')[0]})")
        if not members or started.intersection(members) or skipped.intersection(members):
            raise ValueError("unmapped or partial class skip")
        classes[name] = members
        skipped.update(members)
    if not failures <= started or started | skipped != found.keys() or failures & skipped:
        raise ValueError(stream.getvalue()[-1000:])
    output = {
        "labels": found,
        "failed": sorted(failures),
        "skipped": sorted(skipped),
        "tail": stream.getvalue()[-16000:] if failures else "",
        "passed": {k: k not in failures for k in found if k not in skipped},
    }
    if classes:
        output["class_skips"] = classes
    if profile is not None:
        output["profile"] = profile.data
    return output


if __name__ == "__main__":
    with redirect_stdout(sys.stderr):
        result = main()
    print(json.dumps(result, sort_keys=True))
