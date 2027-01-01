"""Collect order relations inside the same WASI isolation as the archived comparison."""

import builtins
import json
import math
import os
import sys
import warnings

ERRORS = (
    ArithmeticError,
    ValueError,
    TypeError,
    LookupError,
    AttributeError,
    NameError,
    StopIteration,
    RuntimeError,
    AssertionError,
)


def load(text):
    scope = {"__builtins__": {k: getattr(builtins, k) for k in allow}}
    exec(compile(text, "worker.py", "exec"), scope)  # noqa: S102
    return scope[name]


def clone(xs):
    return [v.copy() if type(v) is list else v for v in xs]


def matches(a, b):
    if type(a) is not type(b):
        return False
    if type(a) in (tuple, list):
        return len(a) == len(b) and all(matches(x, y) for x, y in zip(a, b))
    if type(a) is dict:
        return a.keys() == b.keys() and all(matches(a[k], b[k]) for k in a)
    return a == b


def parts(x):
    return x if type(x) in (tuple, list) else (x,)


def ordered(x):
    return type(x) in (bool, int, str) or type(x) is float and math.isfinite(x)


def measure(text):
    try:
        fn = load(text)
    except (*ERRORS, SyntaxError, ImportError):
        return [[0, 0, True], None]
    passed = errors = weak = strict = offset = 0
    usable = shape is not None
    for i, (args, want) in enumerate(zip(inputs, reference, strict=True)):
        try:
            value = fn(*clone(args))
            if matches(value, want):
                passed |= 1 << i
        except ERRORS:
            errors |= 1 << i
            usable = False
            continue
        if not usable:
            continue
        if type(value) is not type(want) or len(parts(value)) != len(parts(want)):
            usable = False
            continue
        for actual, expected in zip(parts(value), parts(want), strict=True):
            if type(actual) is not type(expected) or not ordered(actual):
                usable = False
                break
            weak |= (actual >= expected) << offset
            strict |= (actual > expected) << offset
            offset += 1
    return [[passed, errors, False], [weak, strict] if usable else None]


def schema(values):
    tag = type(values[0])
    if not all(type(v) is tag and all(map(ordered, parts(v))) for v in values):
        return None
    lengths = [len(parts(v)) for v in values]
    if not 0 < sum(lengths) <= 2048:
        return None
    return [tag.__name__, lengths]


if __name__ == "__main__":
    if sys.platform != "wasi" or os.environ or os.listdir("/") != ["lib"]:
        raise RuntimeError("expected isolated guest")
    warnings.simplefilter("ignore")
    for line in sys.stdin:
        item = json.loads(line)
        if type(item) is list:
            name, inputs, source, allow = item
            oracle = load(source)
            reference = [oracle(*clone(xs)) for xs in inputs]
            shape = schema(reference)
            print(len(reference), flush=True)
        else:
            print(json.dumps(shape if item is None else measure(item)), flush=True)
