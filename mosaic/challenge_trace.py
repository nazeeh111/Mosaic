"""Observe real positional calls inside a trusted older pytest suite.

Run as an isolated script. Only bounded data leaves the temporary checkout.
"""

from __future__ import annotations

import ast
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
from challenge_inputs import arguments, key, parse
from challenge_probe import portable

sys.path.pop(0)


def forwarding(module):
    """Find single-input public functions that forward to a constructed object."""
    functions = [fn for fn in module.body if isinstance(fn, ast.FunctionDef)]
    factory = {fn.name: getattr(fn.returns, "id", None) for fn in functions}
    for fn in functions:
        params = fn.args.posonlyargs + fn.args.args
        if fn.name.startswith("_") or not params or len(params) - len(fn.args.defaults) > 1:
            continue
        if any(d is None for d in fn.args.kw_defaults):
            continue
        objects = {}
        for stmt in ast.walk(fn):
            if isinstance(stmt, ast.Assign) and isinstance(stmt.value, ast.Call):
                name = getattr(stmt.value.func, "id", None)
                for target in stmt.targets:
                    if isinstance(target, ast.Name) and name:
                        objects[target.id] = factory.get(name, name)
        for node in ast.walk(fn):
            if not (isinstance(node, ast.Call) and len(node.args) == 1 and not node.keywords):
                continue
            if getattr(node.args[0], "id", None) != params[0].arg:
                continue
            method = getattr(node.func, "attr", "__call__")
            owner = node.func.value if isinstance(node.func, ast.Attribute) else node.func
            cls = objects.get(getattr(owner, "id", None))
            if cls:
                yield cls + "." + method, fn.name


def snapshot(frame, method=False):
    """Take the arguments at entry, before an implementation can mutate them."""
    code = frame.f_code
    namespace = frame.f_globals
    if method:
        owner = namespace.get(code.co_qualname.partition(".")[0])
        if type(owner) is not type:
            return
        namespace = vars(owner)
    fn = namespace.get(code.co_name)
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
    if method:
        if len(args) != 2 or extra:
            return
        args = args[1:]
    with contextlib.suppress(ValueError, RecursionError, OverflowError):
        return key(arguments([*args, *extra]))


class Calls:
    def __init__(self, changed, call):
        self.root = str(Path.cwd()) + os.sep
        self.changed = {p: set(lines) for p, lines in changed.items()}
        self.call = call
        self.live = {}
        self.links = {}
        self.examples = {}
        self.dropped = 0
        self.phases = Counter()

    def pytest_runtest_logreport(self, report):
        if report.when == "call":
            self.phases[report.outcome] += 1

    def wrapper(self, path, method):
        # Restrict discovery to the declaring module and its package entry point.
        for candidate in (path, str(Path(path).with_name("__init__.py"))):
            if candidate not in self.links:
                links = {}
                src = Path(self.root, candidate)
                if (
                    src.is_file()
                    and src.stat().st_size <= 262144
                    and (module := parse(src.read_bytes()))
                ):
                    for target, name in forwarding(module):
                        call = candidate + ":" + name
                        if self.call in (None, call):
                            links.setdefault(target, set()).add(call)
                self.links[candidate] = links
            found = self.links[candidate].get(method, ())
            if len(found) == 1:
                return next(iter(found))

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
        method = code.co_qualname != code.co_name
        if method:
            name = (
                self.wrapper(path, code.co_qualname) if code.co_qualname.count(".") == 1 else None
            )
        if name and self.call in (None, name):
            args = snapshot(frame, method)
            if args is not None:
                # Record the outermost callable as the user-facing entry.
                self.live[frame] = [name, args, 0, not self.live, method]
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
            name, args, reached, outer, method = self.live.pop(frame)
            try:
                portable(value)
            except (ValueError, RecursionError):
                return self.step
            if len(self.examples) >= 4096 and (name, args) not in self.examples:
                self.dropped += 1
            else:
                # A call can reach an edit on only some invocations.
                rank = (reached, int(outer), int(value is not None), int(not method))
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
        forwarded = {}
        for name in sorted(by_name, key=rank)[:6]:
            rows = sorted(by_name[name], key=lambda r: (r[0], -len(r[1])), reverse=True)
            calls[name] = [json.loads(s) for _, s in rows[:96]]
            forwarded[name] = sum(not score[3] for score, _ in rows[:96])
        return {
            "calls": calls,
            "forwarded": forwarded,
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
