"""Combine categorical guards while retaining independent writes that follow a default."""

from __future__ import annotations

import ast
from collections import defaultdict
from textwrap import dedent

from .analogy import simple
from .edits import Edit
from .propagation import _parse


def _category(edit):
    """Recognize a single early return or a larger edit's leading exclusion."""
    if not edit.text or len(edit.text) > 8192:
        return None
    src = dedent(edit.text)
    # An unchanged following line may supply the suite in the full file.
    if src.rstrip().endswith(":"):
        src = src.rstrip() + "\n    pass"
    module = _parse(src)
    if not module or len(module.body) != 1 or not isinstance(module.body[0], ast.If):
        return None
    node = module.body[0]
    early = edit.start == edit.end
    test = node.test
    if early:
        if not (
            len(node.body) == 1
            and isinstance(node.body[0], ast.Return)
            and node.body[0].value is None
            and not node.orelse
        ):
            return None
    elif isinstance(test, ast.BoolOp) and isinstance(test.op, ast.And):
        test = test.values[0]
    if not isinstance(test, ast.Compare) or len(test.ops) != 1:
        return None
    op, selector, value = test.ops[0], test.left, test.comparators[0]
    if early and isinstance(op, ast.Eq):
        terms = [value]
    elif isinstance(op, ast.In if early else ast.NotIn) and isinstance(
        value, (ast.Tuple, ast.List)
    ):
        terms = value.elts
    else:
        return None
    if not 1 <= len(terms) <= 8 or not all(
        isinstance(t, ast.Constant) and type(t.value) in (str, int) for t in terms
    ):
        return None
    if not early and isinstance(selector, ast.Call):
        f = selector.func
        if (
            selector.args
            or selector.keywords
            or not isinstance(f, ast.Attribute)
            or f.attr not in ("upper", "lower")
            or not all(
                isinstance(t.value, str) and getattr(t.value, f.attr)() == t.value for t in terms
            )
        ):
            return None
        selector = f.value
    if not simple(selector) or isinstance(selector, ast.Constant):
        return None
    return early, ast.unparse(selector), tuple(t.value for t in terms)


def _default(module, line):
    """A literal initializer immediately precedes a conditional rewrite."""
    for fn in ast.walk(module):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for stmt, following in zip(fn.body, fn.body[1:]):
            if not (
                stmt.lineno == stmt.end_lineno == line
                and isinstance(stmt, ast.Assign)
                and len(stmt.targets) == 1
                and isinstance(stmt.value, ast.Constant)
                and isinstance(following, ast.If)
            ):
                continue
            target = stmt.targets[0]
            if not (
                simple(target)
                or (
                    isinstance(target, ast.Subscript)
                    and simple(target.value)
                    and isinstance(target.slice, ast.Constant)
                )
            ):
                continue
            return any(
                isinstance(other, ast.Assign)
                and len(other.targets) == 1
                and ast.dump(other.targets[0]) == ast.dump(target)
                for other in [*following.body, *following.orelse]
            )
    return False


def alternatives(space, modules, edits):
    grouped = defaultdict(list)
    for bit, edit in edits:
        base = space.base[edit.path]
        if edit.path not in modules or not edit.start or base[edit.start - 1] != "\n":
            continue
        if item := _category(edit):
            early, selector, terms = item
            grouped[edit.path, edit.start, selector].append((bit, early, terms))
    for (path, start, selector), records in grouped.items():
        if len(records) < 2:
            continue
        text = space.base[path]
        line = text.count("\n", 0, start) + 1
        raw = text[start:].partition("\n")[0]
        body = raw.lstrip(" \t")
        indent = raw[: len(raw) - len(body)]
        if not indent or not body.strip() or ";" in body:
            continue
        child = indent + ("\t" if indent.endswith("\t") else "    ")
        ending = "\r\n" if raw.endswith("\r") else "\n"
        narrow = _default(modules[path], line)
        for x, early, a in records:
            if not early:
                continue
            for y, other, b in records:
                if other:
                    if y <= x or set(a) <= set(b) or set(b) <= set(a):
                        continue
                elif not narrow or not set(a) < set(b):
                    continue
                terms = tuple(dict.fromkeys((*a, *b)))
                if len(terms) > 8 or len({type(t) for t in terms}) != 1:
                    continue
                if narrow:
                    replacement = f"{indent}if {selector} not in {terms!r}:{ending}{child}{body}"
                    trial = Edit(path, start, start + len(raw), replacement)
                else:
                    replacement = (
                        f"{indent}if {selector} in {terms!r}:{ending}{child}return{ending}"
                    )
                    trial = Edit(path, start, start, replacement)
                yield (
                    trial,
                    {
                        "kind": "scope",
                        "action": "default" if narrow else "return",
                        "line": line,
                        "path": path,
                        "origins": [x, y],
                        "support": sorted({m for m in space.originals if m & (x | y)}),
                    },
                )


def complementary(site, voters, rows, unknown):
    """A concrete gain and loss between distinct versions justify priority."""
    x, y = site["origins"]
    for left in voters:
        if not left & x:
            continue
        for right in voters:
            if left == right or not right & y:
                continue
            shared = ~(unknown.get(left, 0) | unknown.get(right, 0))
            a = shared & rows[left] & ~rows[right]
            b = shared & rows[right] & ~rows[left]
            if a and b:
                return {"parents": [left, right], "gains": [a, b]}
