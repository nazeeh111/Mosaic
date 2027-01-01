"""Bounded facts about function arguments, with a closed Python spelling for each.

No user text, result or example constant enters the grammar. The live test
probe also imports this file in isolated Python, without the Mosaic package.
"""

from __future__ import annotations

import math

# Name, relative cost and spelling. Operations prefixed with @ are builtins.
# The relative costs make a direct comparison cheaper than a scan of a sequence.
RULES = {
    "none": (1, "{x} is None"),
    "empty": (1, "not {x}"),
    "neg": (1, "{x} < 0"),
    "pos": (1, "{x} > 0"),
    "one": (1, "{x} == 1"),
    "singleton": (1, "@len({x}) == 1"),
    "equals": (1, "{x} == {y}"),
    "less": (1, "{x} < {y}"),
    "even": (2, "{x} % 2 == 0"),
    "pairs": (2, "@len({x}) % 2 == 0"),
    "size": (2, "@len({x}) == @len({y})"),
    "shorter": (2, "@len({x}) < @len({y})"),
    "fits": (2, "@len({x}) < {y}"),
    "exact": (2, "@len({x}) == {y}"),
    "inside": (2, "{y} < @len({x})"),
    "ends": (3, "{x} and {x}[0] == {x}[-1]"),
    "alpha": (3, "{x}.isalpha()"),
    "digits": (3, "{x}.isdigit()"),
    "upper": (3, "{x}.isupper()"),
    "lower": (3, "{x}.islower()"),
    "space": (3, "{x}.isspace()"),
    "trimmed": (3, "{x}.strip() == {x}"),
    "any": (3, "@any({x})"),
    "all": (3, "@all({x})"),
    "repeated": (4, "@len(@set({x})) != @len({x})"),
    "reverse": (4, "{x} == {x}[::-1]"),
    "ascending": (5, "@list({x}) == @sorted({x})"),
    "descending": (5, "@list({x}) == @sorted({x}, reverse=True)"),
}
BASIC = {"none", "empty", "neg", "pos", "one", "singleton", "even", "pairs"}
WIDTH = 6
MAX_CALLS = 2048


def expression(key, params, prefix=""):
    """Render only an action from the closed vocabulary."""
    op, *indices = key
    template = RULES[op][1]
    if len(indices) != 1 + int("{y}" in template) or any(
        type(i) is not int or not 0 <= i < len(params) for i in indices
    ):
        raise ValueError("invalid condition")
    return template.replace("@", prefix).format(x=params[indices[0]], y=params[indices[-1]])


def scalar(x):
    t = type(x)
    return (
        x is None
        or t is bool
        or t is int
        and x.bit_length() <= 1024
        or t is float
        and math.isfinite(x)
        or (t is str or t is bytes)
        and len(x) <= 4096
    )


def facts(args):
    """Use exact built-in types. Never ask a user object to compare or convert."""
    if not 1 <= len(args) <= WIDTH:
        raise ValueError("use one to six positional parameters")
    result = {}
    numbers, sizes, safe = {}, {}, set()
    for i, x in enumerate(args):
        t = type(x)
        result["none", i] = x is None
        if t is list or t is tuple or t is dict or t is str or t is bytes:
            sizes[i] = len(x)
            result["singleton", i] = len(x) == 1
            result["pairs", i] = len(x) % 2 == 0
            result["empty", i] = not x
            if t is dict or len(x) > 256:
                continue
            if (t is list or t is tuple) and not all(scalar(v) for v in x):
                continue
            result["ends", i] = bool(x) and x[0] == x[-1]
            result["repeated", i] = len(set(x)) != len(x)
            result["reverse", i] = x == x[::-1]
            if t is str or t is bytes:
                result["alpha", i] = x.isalpha()
                result["digits", i] = x.isdigit()
                result["upper", i] = x.isupper()
                result["lower", i] = x.islower()
                result["space", i] = x.isspace()
                result["trimmed", i] = x.strip() == x
            else:
                result["any", i] = any(x)
                result["all", i] = all(x)
            if not x or x[0] is not None and all(type(v) is type(x[0]) for v in x):
                result["ascending", i] = list(x) == sorted(x)
                result["descending", i] = list(x) == sorted(x, reverse=True)
        elif scalar(x):
            result["empty", i] = not x
            if t is int or t is float:
                numbers[i] = x
                result["neg", i] = x < 0
                result["pos", i] = x > 0
                result["one", i] = x == 1
                if t is int:
                    result["even", i] = x % 2 == 0
        else:
            continue
        for j in safe:
            if t is type(args[j]):
                result["equals", j, i] = args[j] == x
        safe.add(i)
    for values, eq, lt in ((numbers, None, "less"), (sizes, "size", "shorter")):
        for i, a in values.items():
            for j, b in values.items():
                if i != j:
                    result[lt, i, j] = a < b
                if eq and i < j:
                    result[eq, i, j] = a == b
    for i, n in sizes.items():
        for j, x in numbers.items():
            result["fits", i, j] = n < x
            result["exact", i, j] = n == x
            result["inside", i, j] = x < n
    return result


def catalog(calls):
    """All predicates defined on every observed call, and their true positions."""
    if not calls:
        return []
    order = {op: i for i, op in enumerate(RULES)}
    common = set(calls[0])
    for observation in calls[1:]:
        common.intersection_update(observation)
    return [
        (key, sum(row[key] << i for i, row in enumerate(calls)))
        for key in sorted(common, key=lambda k: (RULES[k[0]][0], order[k[0]], k[1:]))
    ]
