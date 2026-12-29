"""Run an unmodified upstream test module with its historical pytest and testdir fixture."""

import io
import json
import os
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path


class Observe:
    def __init__(self):
        self.names = []
        self.verdicts = {}
        self.internal = None

    def pytest_internalerror(self, excinfo):
        self.internal = excinfo.value

    def pytest_collection_finish(self, session):
        self.names = [item.nodeid for item in session.items]

    def pytest_runtest_logreport(self, report):
        row = self.verdicts.setdefault(report.nodeid, {})
        if report.when in row:
            raise RuntimeError("duplicate phase")
        row[report.when] = report.outcome


def main():
    test, edited = sys.argv[1:]
    root = Path.cwd()
    packages = [str(root / "src"), str(root / "deps")]
    sys.path[:0] = packages
    # The fixture display regression starts a separate interpreter with -bb.
    os.environ.update(
        PYTHONPATH=os.pathsep.join(packages), PYTHONNOUSERSITE="1", PYTHONDONTWRITEBYTECODE="1"
    )
    target = root / edited
    try:
        compile(target.read_bytes(), str(target), "exec")
        import pytest
        from _pytest import logging, setuponly
    except (NameError, AttributeError, ImportError, SyntaxError, TypeError) as exc:
        tb = exc.__traceback__
        while tb and Path(tb.tb_frame.f_code.co_filename).resolve() != target:
            tb = tb.tb_next
        if tb is None and not isinstance(exc, SyntaxError):
            raise
        return {"load": type(exc).__name__, "passed": False}
    if target not in {Path(m.__file__).resolve() for m in (logging, setuponly)}:
        raise RuntimeError("fixture module imported from a different checkout")
    watch = Observe()
    stream = io.StringIO()
    with redirect_stdout(stream), redirect_stderr(stream):
        code = pytest.main(
            ["-q", "--color=no", "-p", "pytester", "--disable-warnings", "--tb=short", test],
            plugins=[watch],
        )
    if code == 3 and not watch.names and not watch.verdicts:
        line = startup_failure(watch.internal, target)
        if line:
            return {
                "startup": "AttributeError",
                "line": line,
                "passed": False,
                "log": stream.getvalue()[-2400:],
            }
    if code not in (0, 1) or not watch.names or set(watch.names) != watch.verdicts.keys():
        raise RuntimeError(stream.getvalue()[-2400:])
    failed = []
    for name in sorted(watch.names):
        phases = watch.verdicts[name]
        if "skipped" in phases.values() or set(phases) - {"setup", "call", "teardown"}:
            raise RuntimeError("incomplete upstream test")
        if "failed" in phases.values():
            failed.append(name)
        elif phases != {"setup": "passed", "call": "passed", "teardown": "passed"}:
            raise RuntimeError("missing phase")
    if bool(code) != bool(failed):
        raise RuntimeError("pytest exit status mismatch")
    return {
        "passed": not failed,
        "names": sorted(watch.names),
        "failed": failed,
        "log": stream.getvalue()[-2400:],
    }


def startup_failure(error, target):
    """Accept only a direct failure in the edited module's own session-start hook."""
    if type(error) is not AttributeError:
        return None
    tb = error.__traceback__
    startup = False
    while tb:
        code = tb.tb_frame.f_code
        inside = Path(code.co_filename).resolve() == target
        if inside and code.co_name == "pytest_sessionstart":
            startup = True
        if not tb.tb_next and inside and startup:
            return tb.tb_lineno
        tb = tb.tb_next
    return None


if __name__ == "__main__":
    print(json.dumps(main()))
