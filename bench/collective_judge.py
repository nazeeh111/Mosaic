"""Grade with a separately implemented, type-aware comparison inside WASI."""

import builtins
import json
import os
import sys
import warnings


def signature(value):
    if type(value) in (tuple, list):
        return type(value), tuple(map(signature, value))
    if type(value) is dict:
        return dict, frozenset((k, signature(v)) for k, v in value.items())
    return type(value), value


def run(text):
    env = {"__builtins__": {name: getattr(builtins, name) for name in names}}
    exec(compile(text, "check.py", "exec"), env)  # noqa: S102
    candidate = env[entry]
    return candidate


def grade(text):
    program = run(text)
    result = 0
    for i, (args, answer) in enumerate(zip(cases, expected, strict=True)):
        try:
            value = program(*[a[:] if type(a) is list else a for a in args])
            if signature(value) == answer:
                result |= 1 << i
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
            pass
    return result


if __name__ == "__main__":
    if sys.platform != "wasi" or os.environ or os.listdir("/") != ["lib"]:
        raise RuntimeError("expected a guest with only the standard library")
    warnings.simplefilter("ignore")
    for line in sys.stdin:
        data = json.loads(line)
        if isinstance(data, list):
            entry, cases, answer_program, names = data
            reference = run(answer_program)
            expected = [signature(reference(*args)) for args in json.loads(line)[1]]
            print(len(cases), flush=True)
        else:
            print(grade(data), flush=True)
