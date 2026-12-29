"""Standard I/O worker for the archived model comparison. Runs only in WASI."""

import builtins
import json
import os
import sys
import warnings


def load(program):
    scope = {"__builtins__": allowed.copy()}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        exec(compile(program, "candidate.py", "exec"), scope)  # noqa: S102
    return scope[entry]


def clone(row):
    return [x.copy() if type(x) is list else x for x in row]


def matches(x, y):
    if type(x) is not type(y):
        return False
    if type(x) in (tuple, list):
        return len(x) == len(y) and all(matches(a, b) for a, b in zip(x, y))
    if type(x) is dict:
        return x.keys() == y.keys() and all(matches(x[k], y[k]) for k in x)
    return x == y


PROGRAM_ERRORS = (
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


def test(source):
    try:
        f = load(source)
    except (*PROGRAM_ERRORS, SyntaxError, ImportError):
        return [0, 0, True]
    passed = raised = 0
    for i, (row, answer) in enumerate(zip(inputs, expected, strict=True)):
        try:
            if matches(f(*clone(row)), answer):
                passed |= 1 << i
        except PROGRAM_ERRORS:
            raised |= 1 << i
    return [passed, raised, False]


if __name__ == "__main__":
    if sys.platform != "wasi" or os.environ or os.listdir("/") != ["lib"]:
        raise RuntimeError("expected a guest with only the standard library")
    for line in sys.stdin:
        item = json.loads(line)
        if isinstance(item, list):
            entry, inputs, reference, names = item
            allowed = {k: getattr(builtins, k) for k in names}
            oracle = load(reference)
            expected = [oracle(*clone(row)) for row in inputs]
            print(len(expected), flush=True)
        else:
            print(json.dumps(test(item)), flush=True)
