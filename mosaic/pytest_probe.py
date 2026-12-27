"""Optional pytest adapter. Run as a standalone script under the project's Python."""

from __future__ import annotations

import contextlib
import io
import json
import os
import sys
from pathlib import Path

try:
    import pytest
except ImportError:
    raise SystemExit(
        "pytest is missing from this interpreter. Install mosaic-recovery[pytest] in the project environment."
    ) from None

# Isolated mode omits the adapter directory from sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from unittest_probe import Coverage

sys.path.pop(0)


class Observations:
    def __init__(self):
        self.names = []
        self.calls = {}
        self.problems = []
        self.phases = {}
        config = json.loads(os.environ.get("MOSAIC_COVERAGE", "null"))
        self.profile = Coverage(Path.cwd(), config["paths"]) if config else None
        self.index = {n: i for i, n in enumerate(config["names"])} if config else {}

    def pytest_collection_finish(self, session):
        self.names = [item.nodeid for item in session.items]
        if len(set(self.names)) != len(self.names):
            self.problems.append("duplicate test ID")
        if self.profile and set(self.names) != self.index.keys():
            self.problems.append("profile collection changed")

    def pytest_collectreport(self, report):
        if not report.passed:
            self.problems.append(f"collection {report.outcome}: {report.nodeid}")

    @pytest.hookimpl(wrapper=True, tryfirst=True)
    def pytest_runtest_protocol(self, item, nextitem):
        if self.profile and item.nodeid in self.index:
            with self.profile.test(self.index[item.nodeid]):
                return (yield)
        return (yield)

    @pytest.hookimpl(wrapper=True, tryfirst=True)
    def pytest_runtest_makereport(self, item, call):
        report = yield
        name = item.nodeid
        self.phases.setdefault(name, []).append(report.when)
        if report.skipped or hasattr(report, "wasxfail"):
            self.problems.append(f"incomplete or expected failure: {name}")
        elif report.when == "call":
            if report.failed and not (
                call.excinfo and call.excinfo.errisinstance((AssertionError, pytest.fail.Exception))
            ):
                self.problems.append(f"unexpected exception: {name}")
            self.calls[name] = bool(report.passed)
        elif not report.passed:
            self.problems.append(f"{report.when} {report.outcome}: {name}")
        return report

    def complete(self, code):
        return (
            self.calls
            and not self.problems
            and self.calls.keys() == set(self.names)
            and all(self.phases[node] == ["setup", "call", "teardown"] for node in self.names)
            and int(code) == (0 if all(self.calls.values()) else 1)
        )


def main():
    start, *pattern = sys.argv[1:]
    recorder = Observations()
    args = ["-q", "-p", "no:cacheprovider"]
    if pattern:
        args.extend(["-o", "python_files=" + pattern[0]])
    args.append("./" + start)
    os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    sys.path.insert(0, str(Path.cwd()))
    with contextlib.redirect_stdout(io.StringIO()) as log:
        code = pytest.main(args, plugins=[recorder])
    if not recorder.complete(code):
        print(", ".join(recorder.problems[:4]) or "incomplete pytest session", file=sys.stderr)
        print(log.getvalue()[-700:], file=sys.stderr)
        return 2
    reply = recorder.calls
    if recorder.profile:
        reply = {"checks": recorder.calls, "hits": recorder.profile.data}
    print(json.dumps(reply, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
