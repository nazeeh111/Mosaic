"""Observe real positional calls inside a trusted older pytest suite.

Run as an isolated script. Only bounded data leaves the temporary checkout.
"""

from __future__ import annotations

import contextlib
import inspect
import json
import os
import sys
import tempfile
from collections import Counter
from pathlib import Path

# -I omits this script's directory. Use the same input limits as search.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from challenge_inputs import arguments, key
from challenge_probe import portable

sys.path.pop(0)


def snapshot(frame):
    """Take the arguments at entry, before an implementation can mutate them."""
    code = frame.f_code
    fn = frame.f_globals.get(code.co_name)
    if not inspect.isfunction(fn) or fn.__code__ is not code or code.co_argcount > 12:
        return
    local = frame.f_locals
    names = code.co_varnames
    n = code.co_argcount
    end = n + code.co_kwonlyargcount
    for name in names[n:end]:
        if local[name] is not (fn.__kwdefaults__ or {}).get(name, object()):
            return
    extra = ()
    if code.co_flags & inspect.CO_VARARGS:
        extra = local[names[end]]
        end += 1
    if code.co_flags & inspect.CO_VARKEYWORDS and local[names[end]]:
        return
    args = [local[k] for k in names[:n]]
    for default in reversed(() if extra else fn.__defaults__ or ()):
        if args[-1] is not default:
            break
        args.pop()
    with contextlib.suppress(ValueError, RecursionError, OverflowError):
        return key(arguments([*args, *extra]))


class Calls:
    def __init__(self, changed, call):
        self.root = str(Path.cwd()) + os.sep
        self.changed = {p: set(lines) for p, lines in changed.items()}
        self.call = call
        self.live = {}
        self.examples = {}
        self.dropped = 0
        self.phases = Counter()

    def pytest_runtest_logreport(self, report):
        if report.when == "call":
            self.phases[report.outcome] += 1

    def trace(self, frame, event, value):
        code = frame.f_code
        if not code.co_filename.startswith(self.root):
            return
        path = code.co_filename[len(self.root) :]
        if path == "conftest.py" or any(
            p.startswith("test") or p.endswith(("_test.py", "conftest.py")) for p in path.split("/")
        ):
            return
        name = path + ":" + code.co_name
        if code.co_qualname == code.co_name and self.call in (None, name):
            args = snapshot(frame)
            if args is not None:
                # Record the outermost callable as the user-facing entry.
                self.live[frame] = [name, args, 0, not self.live]
        frame.f_trace_lines = path in self.changed and bool(self.live)
        if frame.f_trace_lines or frame in self.live:
            return self.step

    def step(self, frame, event, value):
        if (
            event == "line"
            and frame.f_lineno in self.changed[frame.f_code.co_filename[len(self.root) :]]
        ):
            for row in self.live.values():
                row[2] = 1
            frame.f_trace_lines = False
        if event == "return" and frame in self.live:
            name, args, reached, outer = self.live.pop(frame)
            try:
                portable(value)
            except (ValueError, RecursionError):
                return self.step
            if len(self.examples) >= 4096 and (name, args) not in self.examples:
                self.dropped += 1
            else:
                # A call can reach an edit on only some invocations.
                rank = (reached, int(outer), int(value is not None))
                self.examples[name, args] = max(rank, self.examples.get((name, args), ()))
        return self.step

    def reply(self, pytest_version):
        by_name = {}
        for (name, args), score in self.examples.items():
            by_name.setdefault(name, []).append((score, args))

        def rank(name):
            scores = [s for s, _ in by_name[name]]
            return (
                -max(s[0] for s in scores),
                name.rpartition(":")[2].startswith("_"),
                -max(s[1] for s in scores),
                -sum(s[0] for s in scores),
                -sum(s[2] for s in scores),
                -len(scores),
                name,
            )

        # Send only a short list of entry points and their inputs. Never
        # expose test output, expected results, frame locals or tracebacks.
        calls = {}
        for name in sorted(by_name, key=rank)[:6]:
            rows = sorted(by_name[name], key=lambda r: (r[0], -len(r[1])), reverse=True)
            calls[name] = [json.loads(s) for _, s in rows[:96]]
        return {
            "calls": calls,
            "pytest": pytest_version,
            "phases": self.phases,
            "dropped": self.dropped + len(self.examples) - sum(map(len, calls.values())),
        }


def main():
    import pytest

    request = json.loads(sys.argv[1])
    collector = Calls(request["changed"], request["call"])

    class Observe:
        @pytest.hookimpl(wrapper=True)
        def pytest_runtest_protocol(self, item, nextitem):
            prior = sys.gettrace()
            sys.settrace(collector.trace)
            try:
                return (yield)
            finally:
                sys.settrace(prior)
                collector.live.clear()

    root = Path.cwd()
    sys.path[:0] = [str(root / "src"), str(root)]
    os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    with tempfile.NamedTemporaryFile(dir=root, suffix=".ini") as config:
        flags = ["-q", "-p", "no:cacheprovider", "--rootdir=.", "--confcutdir=.", "-c", config.name]
        with (
            open(os.devnull, "w") as sink,
            contextlib.redirect_stdout(sink),
            contextlib.redirect_stderr(sink),
        ):
            code = pytest.main([*flags, *request["selectors"]], plugins=[collector, Observe()])
    if code or not collector.phases["passed"]:
        return 2
    print(key(collector.reply(pytest.__version__)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
