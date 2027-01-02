"""Run selected pytest node IDs on a fresh physical project tree."""

from __future__ import annotations

import contextlib
import io
import json
import os
import sys
from collections import Counter
from pathlib import Path


def main(task):
    root = Path.cwd()
    profile = None
    if "sites" in task:
        # The project itself can be an old version of pytest. Import only
        # the dependency-free profiler from the parent installation.
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        from mosaic.context_probe import Context
        from mosaic.point_probe import Points

        sys.path.pop(0)
        cls = Points if task["points"] else Context
        profile = cls(root, task["sites"])
    sys.path[:0] = [str(root / "src"), str(root), task["pure"]]
    import pytest

    names = sorted(task["names"])
    index = {}
    mapping = {}
    phases = {}
    sources = list(dict.fromkeys(n.partition("::")[0] for n in names))
    reports = {}
    problems = []
    log = io.StringIO()

    class Recorder:
        @pytest.hookimpl(hookwrapper=True, tryfirst=True)
        def pytest_runtest_protocol(self, item, nextitem):
            if profile is None or item.nodeid not in index:
                yield
            else:
                with profile.test(index[item.nodeid]):
                    yield

        def pytest_collection_modifyitems(self, items):
            # Some published labels stop at the first space *inside* a
            # parameter ID. Include every exact match to that first token.
            requested = set(names)
            chosen = []
            for item in items:
                key = item.nodeid
                label = key if key in requested else key.partition(" ")[0]
                if label in requested:
                    if key in mapping:
                        raise ValueError("duplicate test ID")
                    mapping[key] = label
                    chosen.append(item)
            items[:] = chosen
            missing = requested - set(mapping.values())
            if missing:
                raise ValueError(f"unmapped labels: {sorted(missing)[:3]}")
            index.update({n: i for i, n in enumerate(sorted(mapping))})
            phases.update({n: [] for n in index})

        def pytest_collection_finish(self, session):
            actual = Counter(item.nodeid for item in session.items)
            if actual != Counter(index.keys()):
                problems.append("different collection")

        def pytest_runtest_logreport(self, report):
            key = report.nodeid
            if key not in index:
                problems.append("unknown check")
                return
            phases[key].append(report.when)
            if report.when == "call":
                if report.skipped or hasattr(report, "wasxfail"):
                    problems.append("skip: " + key)
                reports[key] = bool(report.passed)
            elif not report.passed:
                problems.append(report.when + " failed: " + key)

    with contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
        code = int(pytest.main(["-q", "-p", "no:cacheprovider", *sources], plugins=[Recorder()]))
    if (
        problems
        or not reports
        or reports.keys() != index.keys()
        or any(seq != ["setup", "call", "teardown"] for seq in phases.values())
        or code != int(not all(reports.values()))
    ):
        raise ValueError(repr(problems[:4]) + "\n" + log.getvalue()[-2400:])
    for path in task["paths"]:
        name = path.removeprefix("src/").removesuffix(".py").replace("/", ".")
        if name not in sys.modules or Path(sys.modules[name].__file__).resolve() != root / path:
            raise ValueError("missing project module " + name)
    row = {
        "passed": reports,
        "labels": mapping,
        "loaded": task["paths"],
        "failed": sorted(n for n, v in reports.items() if not v),
        "skipped": [],
        "tail": log.getvalue()[-2500:] if not all(reports.values()) else "",
    }
    if profile:
        row["profile"] = profile.data
    return row


if __name__ == "__main__":
    if (
        not sys.flags.isolated
        or sys.flags.optimize
        or not os.environ.get("PYTEST_DISABLE_PLUGIN_AUTOLOAD")
    ):
        raise RuntimeError("unexpected Python options")
    with contextlib.redirect_stdout(sys.stderr):
        result = main(json.load(sys.stdin))
    print(json.dumps(result, sort_keys=True))
