"""Run one reviewed Python function in a disposable checkout. No Mosaic import required."""

from __future__ import annotations

import contextlib
import importlib
import inspect
import json
import math
import os
import signal
import sys
from pathlib import Path


class Cutoff(BaseException):
    pass


def canonical(value):
    return json.dumps(
        value, sort_keys=True, allow_nan=False, ensure_ascii=True, separators=(",", ":")
    )


def portable(value, depth=0, remaining=None):
    """Encode only bounded built-in values, preserving types and avoiding user repr()."""
    kind = type(value)
    if remaining is None:
        remaining = [1024]
    remaining[0] -= 1
    if depth > 8 or remaining[0] < 0:
        raise ValueError
    if value is None or kind is bool:
        return value
    if kind is int and value.bit_length() <= 512:
        return value
    if kind is float and math.isfinite(value):
        return value
    if kind is str and len(value) <= 1024:
        return value
    if kind in (list, tuple) and len(value) <= 128:
        parts = [portable(x, depth + 1, remaining) for x in value]
        return parts if kind is list else {"tuple": parts}
    if isinstance(value, tuple) and tuple.__len__(value) <= 128:
        fields = vars(kind).get("_fields")
        if (
            type(fields) is tuple
            and len(fields) == tuple.__len__(value)
            and all(type(x) is str and x.isidentifier() for x in fields)
        ):
            parts = [portable(x, depth + 1, remaining) for x in tuple.__iter__(value)]
            return {"record": [kind.__module__ + "." + kind.__qualname__, list(fields), parts]}
    if kind is dict and len(value) <= 128 and all(type(k) is str and len(k) <= 1024 for k in value):
        return {"dict": {k: portable(v, depth + 1, remaining) for k, v in value.items()}}
    raise ValueError


def locate(relative, name):
    root = Path.cwd()
    path = (root / relative).resolve()
    if not path.is_relative_to(root) or path.suffix != ".py":
        raise ValueError("expected a Python file inside the checkout")
    parent = path.parent
    while parent != root and (parent / "__init__.py").is_file():
        parent = parent.parent
    parts = list(path.relative_to(parent).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    if not parts or not all(part.isidentifier() for part in parts):
        raise ValueError("unsupported module name")
    sys.path[:0] = list(dict.fromkeys(map(str, (parent, root, path.parent))))
    module = importlib.import_module(".".join(parts))
    if Path(module.__file__).resolve() != path:
        raise ValueError("import resolved outside the requested module")
    function = vars(module)[name]
    if not inspect.isfunction(function) or inspect.iscoroutinefunction(function):
        raise ValueError("expected a synchronous Python function")
    return function


def observe(function, args):
    try:
        inspect.signature(function).bind(*args)
    except (TypeError, ValueError):
        return None
    try:
        try:
            result = function(*args)
        except (MemoryError, RecursionError):
            return None
        except Exception as exc:  # noqa: BLE001 - the exception class is an observation.
            t = type(exc)
            outcome = {"raises": t.__module__ + "." + t.__qualname__}
        else:
            outcome = {"returns": portable(result)}
        return outcome if len(canonical(outcome)) <= 2048 else None
    except (RecursionError, ValueError, OverflowError):
        return None


def probe(request):
    if sys.platform.startswith("linux"):
        import resource

        soft, hard = resource.getrlimit(resource.RLIMIT_AS)
        ceiling = 512 * 1024 * 1024
        if soft == resource.RLIM_INFINITY or soft > ceiling:
            resource.setrlimit(resource.RLIMIT_AS, (ceiling, hard))
    function = locate(request["path"], request["name"])
    timed = hasattr(signal, "ITIMER_PROF")
    # Per-line instrumentation can consume the entire budget during
    # parser initialization. Use it only where the CPU timer is unavailable.
    scan = not timed

    def cutoff(*_):
        raise Cutoff

    def step(frame, event, arg):
        nonlocal remaining
        remaining -= 1
        if remaining < 0:
            raise Cutoff
        return step

    if timed:
        signal.signal(signal.SIGPROF, cutoff)
    outcomes = []
    for args in request["inputs"]:
        remaining = 30000
        try:
            if timed:
                signal.setitimer(signal.ITIMER_PROF, 0.04)
            if scan:
                sys.settrace(step)
            result = observe(function, args)
        except Cutoff:
            result = None
        finally:
            if scan:
                sys.settrace(None)
            if timed:
                signal.setitimer(signal.ITIMER_PROF, 0)
        outcomes.append(result)
    return outcomes


if __name__ == "__main__":
    try:
        payload = json.loads(sys.argv[1])
        with open(os.devnull, "w") as sink, contextlib.redirect_stdout(sink):
            result = probe(payload)
        if "expect" in payload:
            if len(result) != 1 or result[0] is None:
                raise ValueError("unavailable observation")
            status = int(canonical(result[0]) != canonical(payload["expect"]))
        else:
            print(canonical(result))
            status = 0
    except BaseException:  # noqa: BLE001 - even sys.exit(1) must never count as a failing check.
        status = 2
    raise SystemExit(status)
