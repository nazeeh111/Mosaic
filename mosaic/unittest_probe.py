"""Standalone stdlib test adapter. Run with -I and no project-specific imports."""

import contextlib
import io
import json
import os
import sys
import unittest
from collections import defaultdict
from pathlib import Path


class Coverage:
    def __init__(self, root, paths):
        self.lookup = {str(Path(root, path).resolve()): path for path in paths}
        self.data = defaultdict(lambda: defaultdict(int))

    @contextlib.contextmanager
    def test(self, index):
        bit = 1 << index

        def trace(frame, event, arg):
            path = self.lookup.get(frame.f_code.co_filename)
            if not path:
                return None
            lines = self.data[path]

            def local(current, kind, arg):
                if kind == "line":
                    lines[current.f_lineno] |= bit
                return local

            return local

        prior = sys.gettrace()
        sys.settrace(trace)
        try:
            yield
        finally:
            sys.settrace(prior)


class Results(unittest.TestResult):
    def __init__(self):
        super().__init__()
        self.checks = {}
        self.incomplete = []
        request = json.loads(os.environ.get("MOSAIC_COVERAGE", "null"))
        self.profile = Coverage(Path.cwd(), request["paths"]) if request else None
        if request:
            self.indices = {n: i for i, n in enumerate(request["names"])}

    def startTest(self, test):
        name = test.id()
        if name in self.checks:
            self.incomplete.append(f"duplicate test {name}")
        self.checks[name] = False
        if self.profile:
            self.active = self.profile.test(self.indices[name])
            self.active.__enter__()
        super().startTest(test)

    def stopTest(self, test):
        if self.profile:
            self.active.__exit__(None, None, None)
        super().stopTest(test)

    def addSuccess(self, test):
        self.checks[test.id()] = True

    def addExpectedFailure(self, test, err):
        self.checks[test.id()] = True

    def addSkip(self, test, reason):
        self.incomplete.append(f"skipped {test.id()}: {reason}")

    def addError(self, test, err):
        self.incomplete.append(f"error {test.id()}: {err[0].__name__}: {err[1]}")

    def addSubTest(self, test, subtest, err):
        if err is not None and not issubclass(err[0], test.failureException):
            self.addError(subtest, err)
        super().addSubTest(test, subtest, err)


def main():
    sys.path.insert(0, str(Path.cwd()))
    result = Results()
    start, pattern = sys.argv[1:]
    with contextlib.redirect_stdout(io.StringIO()):
        suite = unittest.defaultTestLoader.discover(start, pattern=pattern)
        suite.run(result)
    if result.incomplete or not result.checks:
        print("\n".join(result.incomplete) or "no tests discovered", file=sys.stderr)
        return 2
    reply = result.checks
    if result.profile:
        reply = {"checks": result.checks, "hits": result.profile.data}
    print(json.dumps(reply, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
