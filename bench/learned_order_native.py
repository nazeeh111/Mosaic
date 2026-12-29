"""Run one complete upstream test module in a clean interpreter for each variant."""

from __future__ import annotations

import json
import sys
from collections import Counter
from itertools import product
from pathlib import Path


def calendars():
    """Walk from the Julian calendar date in test_from_julian over one leap cycle."""
    year, month, day = 1858, 11, 5
    for i in range(1461):
        yield (2400000.5 + i,), (year, month, day)
        day += 1
        limit = (31, 28 + (year % 4 == 0), 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
        if day > limit[month - 1]:
            day, month = 1, month + 1
            if month > 12:
                year, month = year + 1, 1


def grids():
    """For every binary 2x2 and 3x3 grid, count all solid 2x2 windows directly."""
    for n in (2, 3):
        for values in product((True, False), repeat=n * n):
            rows = [values[j : j + n] for j in range(0, n * n, n)]
            solid = sum(
                len(set(rows[i][j : j + 2] + rows[i + 1][j : j + 2])) == 1
                for i in range(n - 1)
                for j in range(n - 1)
            )
            yield (rows, n), 3 * solid


def replay(name):
    import pytest

    root = Path.cwd()
    sys.path.insert(0, str(root))
    if name == "convertdate":
        from convertdate import julian as module

        fn, cases, test = module.from_jd, calendars, "tests/test_julian.py"
    elif name == "qrcode":
        from qrcode import util as module

        fn, cases, test = module._lost_point_level2, grids, "qrcode/tests/test_qrcode.py"
    else:
        raise ValueError(name)
    if not Path(module.__file__).resolve().is_relative_to(root):
        raise ValueError("wrong package")
    counts = Counter()

    class Report:
        def pytest_runtest_logreport(self, report):
            if report.when == "call":
                counts[report.outcome] += 1
            elif not report.passed:
                counts["error"] += 1

    options = ["--noconftest", "-p", "no:cacheprovider", "--tb=no", "-q", test]
    code = pytest.main(options, plugins=[Report()])
    if code not in (0, 1) or set(counts) - {"passed", "failed"}:
        raise ValueError("upstream suite incomplete")
    for args, expected in cases():
        try:
            counts["agree" if fn(*args) == expected else "disagree"] += 1
        except (ArithmeticError, TypeError, ValueError, IndexError):
            counts["exception"] += 1
    print(json.dumps(dict(counts), sort_keys=True))


if __name__ == "__main__":
    replay(sys.argv[1])
