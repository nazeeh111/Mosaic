"""Measure which bounded predictions agree without returning example values from WASI."""

import builtins
import json
import math
import os
import sys
import warnings


def run(source):
    env = {"__builtins__": {k: getattr(builtins, k) for k in names}}
    exec(compile(source, "candidate.py", "exec"), env)  # noqa: S102
    return env[entry]


def ordered(a, b):
    if type(a) is not type(b):
        return False
    if type(a) is float:
        return math.isfinite(a) and math.isfinite(b)
    return type(a) in (bool, int, str)


def code(result, want, table):
    if type(result) is not type(want):
        return -1
    if type(want) in (tuple, list):
        if len(result) != len(want) or not all(ordered(a, b) for a, b in zip(result, want)):
            return -1
        value = tuple(result)
    else:
        if not ordered(result, want):
            return -1
        value = result
    if result == want:
        return 0
    return table.setdefault(value, len(table) + 1)


def classify(text):
    f = run(text)
    answer = []
    for i, args in enumerate(cases):
        try:
            value = f(*[a[:] if type(a) is list else a for a in args])
        except (
            ArithmeticError,
            ValueError,
            TypeError,
            LookupError,
            AttributeError,
            NameError,
            StopIteration,
            RuntimeError,
            AssertionError,
        ):
            answer.append(-1)
        else:
            answer.append(code(value, expected[i], tables[i]))
    return answer


if __name__ == "__main__":
    if sys.platform != "wasi" or os.environ or os.listdir("/") != ["lib"]:
        raise RuntimeError("expected a private guest")
    warnings.simplefilter("ignore")
    for line in sys.stdin:
        request = json.loads(line)
        if type(request) is list:
            entry, cases, reference, names = request
            oracle = run(reference)
            expected = [oracle(*args) for args in json.loads(line)[1]]
            tables = [{} for _ in cases]
            print(len(cases), flush=True)
        else:
            print(json.dumps(classify(request)), flush=True)
