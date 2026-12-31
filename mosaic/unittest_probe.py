"""Standalone stdlib test adapter. Run with -I and no project-specific imports."""

import contextlib
import hashlib
import io
import json
import math
import os
import sys
import unittest
from collections import Counter, defaultdict
from pathlib import Path

# Keep this adapter standalone under python -I. A score of zero means
# equal on the supported builtins. Only the runner can award a test pass.
LIMIT = 10_000


def comparison(left, right):
    """Measure outer positions without asking a user object to compare again."""
    t = type(left)
    if (t is not list and t is not tuple and t is not dict) or t is not type(right):
        return None
    if not 2 <= len(left) <= 256 or len(left) != len(right):
        return None
    remaining = 2048

    def keys(a, b):
        if any(type(k) is not str or len(k) > 256 for k in (*a, *b)):
            raise ValueError
        if a.keys() != b.keys():
            raise ValueError
        return sorted(a)

    def cost(a, b, depth):
        nonlocal remaining
        remaining -= 1
        if remaining < 0 or depth > 12:
            raise ValueError
        kind = type(a)
        for value in (a, b):
            if not any(
                type(value) is k
                for k in (tuple, list, dict, type(None), bool, int, float, str, bytes)
            ):
                raise ValueError
        if kind is not type(b) and any(type(x) is k for x in (a, b) for k in (tuple, list, dict)):
            return LIMIT
        if kind is tuple or kind is list or kind is dict:
            width = max(len(a), len(b))
            if width > remaining:
                raise ValueError
            pairs = ((a[k], b[k]) for k in keys(a, b)) if kind is dict else zip(a, b)
            delta = LIMIT * abs(len(a) - len(b))
            delta += sum(cost(x, y, depth + 1) for x, y in pairs)
            return max(1, round(delta / width)) if delta else 0
        for value in (a, b):
            if (type(value) is str or type(value) is bytes) and len(value) > 4096:
                raise ValueError
            if type(value) is float and not math.isfinite(value):
                raise ValueError
            if type(value) is int and value.bit_length() > 1024:
                raise ValueError
        if a == b:
            return 0
        if kind is not type(b):
            return LIMIT
        if kind is int or kind is float:
            return max(1, round(LIMIT * abs(a - b) / (1 + abs(a) + abs(b))))
        if kind is str or kind is bytes:
            same = sum(v == w for v, w in zip(a, b))
            shared = sum((Counter(a) & Counter(b)).values())
            return max(1, LIMIT - round(LIMIT * (same + shared) / (2 * max(len(a), len(b)))))
        return LIMIT

    try:
        order = keys(left, right) if t is dict else range(len(left))
        vector = [cost(left[k], right[k], 0) for k in order]
    except (ArithmeticError, ValueError, RecursionError):
        return None
    if any(vector):
        schema = [t.__name__, list(order)]
        return hashlib.sha256(json.dumps(schema).encode()).hexdigest(), vector
    return None


def locate(tb, parts):
    if tb is None or not parts:
        return None
    path = Path(tb.tb_frame.f_code.co_filename)
    if not path.is_relative_to(Path.cwd()):
        return None
    place = [str(path.relative_to(Path.cwd())), tb.tb_lineno, parts[0]]
    return [hashlib.sha256(json.dumps(place).encode()).hexdigest(), parts[1]]


def from_failure(tb):
    caller = None
    while tb:
        if tb.tb_frame.f_code is unittest.TestCase.assertEqual.__code__:
            args = tb.tb_frame.f_locals
            return locate(caller, comparison(args["first"], args["second"]))
        caller, tb = tb, tb.tb_next
    return None


def response(checks, hint):
    """Discovery, profiling and older callers keep the plain test protocol."""
    if hint and sum(not v for v in checks.values()) == 1 and checks.get(hint[0]) is False:
        result = {"checks": checks, "comparison": hint}
        if len(json.dumps(result)) <= 65534:
            return result
    return checks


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
        self.hint = None
        self.compare = os.environ.get("MOSAIC_ASSERTIONS") == "1"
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

    def addFailure(self, test, err):
        # Some unittest versions remove the assertion frames while formatting.
        if self.compare:
            with contextlib.suppress(Exception):
                if parts := from_failure(err[2]):
                    self.hint = [test.id(), *parts]
        super().addFailure(test, err)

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
    reply = response(result.checks, result.hint)
    if result.profile:
        reply = {"checks": result.checks, "hits": result.profile.data}
    print(json.dumps(reply, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
