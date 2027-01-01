"""Read a bounded panel of labeled function calls from a file or committed examples."""

import ast
import json
from pathlib import Path

from . import lattice
from .challenge_inputs import arguments, key, literal, parse
from .execution import _unique


def examples(path):
    data = path.read_bytes()
    if len(data) > 64000:
        raise ValueError("example file exceeds 64 KB")
    return validate(json.loads(data, object_pairs_hook=_unique))


def parts(value):
    if type(value) is list:
        return "list", value
    if type(value) is dict and set(value) == {"tuple"} and type(value["tuple"]) is list:
        return "tuple", value["tuple"]
    return None, [value]


def validate(cases):
    if type(cases) is not list or not 1 <= len(cases) <= 256:
        raise ValueError("provide 1 to 256 labeled calls")
    known = {}
    for case in cases:
        if type(case) is not dict or set(case) != {"args", "expected"}:
            raise ValueError("each example needs args and expected")
        args = arguments(case["args"])
        if any(type(x) in (dict, list) for x in args):
            raise ValueError("use immutable scalar arguments")
        value = case["expected"]
        kind, items = parts(value)
        if kind != parts(cases[0]["expected"])[0] or len(items) > 128:
            raise ValueError("expected one output shape, at most 128 values per call")
        for item in items:
            lattice.ordered([item])
        if known.setdefault(key(args), key(value)) != key(value):
            raise ValueError("conflicting answers for a call")
    if not 1 <= sum(len(parts(c["expected"])[1]) for c in cases) <= 2048:
        raise ValueError("expected 1 to 2048 total output positions")
    if len(key(cases)) > 64000:
        raise ValueError("encoded examples too large")
    return cases


def assertions(body):
    for stmt in body:
        if (
            isinstance(stmt, ast.Assert)
            and isinstance(stmt.test, ast.Compare)
            and len(stmt.test.ops) == 1
            and isinstance(stmt.test.ops[0], ast.Eq)
        ):
            yield stmt.test.left, stmt.test.comparators[0]
        elif (
            isinstance(stmt, ast.Expr)
            and isinstance(stmt.value, ast.Call)
            and getattr(stmt.value.func, "attr", None) == "assertEqual"
            and len(stmt.value.args) >= 2
        ):
            yield stmt.value.args[:2]


def checked_calls(ws, path, name):
    """Infer examples only from explicitly imported functions and direct equalities."""
    module = path[:-3].replace("/", ".").removesuffix(".__init__")
    cases = {}
    for filename, (raw, _) in sorted(ws.files.items()):
        if not filename.endswith(".py") or len(raw) > 262144:
            continue
        stem = Path(filename).stem
        ids = {
            t.split("[")[0].replace("::", ".")
            for t in ws.names
            if t.startswith(filename + "::") or stem in t.split(".")
        }
        if not ids:
            continue
        tree = parse(raw)
        if not tree:
            continue
        imported = any(
            isinstance(n, ast.ImportFrom)
            and not n.level
            and n.module
            and (n.module == module or module.endswith("." + n.module))
            and any(a.name == name and not a.asname for a in n.names)
            for n in tree.body
        )
        if not imported:
            continue
        for fn in ast.walk(tree):
            if not isinstance(fn, ast.FunctionDef) or not any(
                t.endswith("." + fn.name) for t in ids
            ):
                continue
            for left, right in assertions(fn.body):
                for call, want in [(left, right), (right, left)]:
                    if (
                        not isinstance(call, ast.Call)
                        or not isinstance(call.func, ast.Name)
                        or call.func.id != name
                    ):
                        continue
                    args = next(literal(call, name), None)
                    if args is None:
                        continue
                    try:
                        value = ast.literal_eval(want)
                        if type(value) is tuple:
                            value = {"tuple": list(value)}
                        case = {"args": args, "expected": value}
                        validate([case])
                    except (ValueError, TypeError, RecursionError, OverflowError):
                        continue
                    cases[key(case)] = case
    if not cases:
        raise ValueError("no direct literal test equalities found, supply a JSON file of examples")
    return validate(list(cases.values()))
