"""Standalone stdlib test adapter. Run with -I and no project-specific imports."""

import contextlib
import io
import json
import sys
import unittest
from pathlib import Path


class Results(unittest.TestResult):
    def __init__(self):
        super().__init__()
        self.checks = {}
        self.incomplete = []

    def startTest(self, test):
        name = test.id()
        if name in self.checks:
            self.incomplete.append(f"duplicate test {name}")
        self.checks[name] = False
        super().startTest(test)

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
    print(json.dumps(result.checks, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
