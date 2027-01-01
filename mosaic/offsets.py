"""Local, source-preserving repairs of bounds in failed Python programs.

A name used in the construction of a bound is a separate possible
coordinate from the bound itself. Shifting an index, an exponent or a
precision by one can be quite different from shifting the final value.
All proposed programs still have to run against the original checks.
"""

from __future__ import annotations

import ast
import itertools
import re
import warnings
from dataclasses import dataclass

ORDER = {ast.Lt: b"<", ast.LtE: b"<=", ast.Gt: b">", ast.GtE: b">="}
FLIP = {b"<": b"<=", b"<=": b"<", b">": b">=", b">=": b">"}
ROLES = ("closure", "index", "stop", "argument", "bound", "start", "result")


@dataclass(frozen=True)
class Change:
    path: str
    line: int
    start: int
    stop: int
    replacement: str
    role: str
    inherited: bool
    shift: int

    def apply(self, source):
        data = source.encode()
        return (data[: self.start] + self.replacement.encode() + data[self.stop :]).decode()

    def order(self, lexical=False):
        position = (self.path, self.start, self.stop, -self.shift, self.replacement)
        if lexical:
            return position
        return self.inherited, ROLES.index(self.role), *position


def parse(source):
    if not source or len(source) > 200_000:
        return None
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            tree = ast.parse(source)
            if sum(1 for _ in ast.walk(tree)) <= 12_000:
                return tree
    except (SyntaxError, ValueError, RecursionError, OverflowError):
        pass
    return None


def contexts(tree):
    """Find the selected expressions. Do not target while comparisons directly."""
    for node in ast.walk(tree):
        if isinstance(node, (ast.If, ast.IfExp)):
            for test in ast.walk(node.test):
                if (
                    isinstance(test, ast.Compare)
                    and len(test.ops) == 1
                    and type(test.ops[0]) in ORDER
                ):
                    yield test
        elif (
            (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "range"
                and len(node.args) in (1, 2, 3)
            )
            or isinstance(node, ast.Subscript)
            and isinstance(node.ctx, ast.Load)
            or isinstance(node, ast.Return)
            and node.value
        ):
            yield node


def arguments(node):
    """Value inputs to a computed bound. Never modify the function being called."""
    if isinstance(node, ast.Call):
        for arg in node.args:
            yield from arguments(arg)
    elif isinstance(node, ast.BinOp):
        yield from arguments(node.left)
        yield from arguments(node.right)
    elif isinstance(node, (ast.Name, ast.Constant)):
        yield node


def locations(node):
    if isinstance(node, ast.Compare):
        yield "closure", node
        right = node.comparators[0]
        if isinstance(right, (ast.Call, ast.BinOp)):
            for arg in arguments(right):
                yield "argument", arg
        yield "bound", right
        yield "bound", node.left
    elif isinstance(node, ast.Call):
        yield "stop", node.args[int(len(node.args) > 1)]
        if len(node.args) > 1:
            yield "start", node.args[0]
    elif isinstance(node, ast.Subscript):
        if isinstance(node.slice, ast.Slice):
            yield "stop", node.slice.upper
            yield "start", node.slice.lower
        else:
            yield "index", node.slice
    else:
        yield "result", node.value


def changes(path, base, source):
    if not path.endswith(".py") or base == source or not (tree := parse(source)):
        return
    old = parse(base)
    try:
        original = {ast.dump(n) for n in contexts(old)} if old else set()
        data = source.encode()
        lines = [0, *(m.end() for m in re.finditer(rb"\r\n?|\n", data))]
        seen = {}
        for owner in itertools.islice(contexts(tree), 512):
            same = ast.dump(owner) in original
            for role, node in locations(owner):
                if node is None:
                    continue
                line = node.lineno
                if role == "closure":
                    a, b = node.left, node.comparators[0]
                    lo = lines[a.end_lineno - 1] + a.end_col_offset
                    hi = lines[b.lineno - 1] + b.col_offset
                    op = ORDER[type(node.ops[0])]
                    if data[lo:hi].strip() != op:
                        continue
                    i = data.index(op, lo, hi)
                    j = i + len(op)
                    variants = [(0, FLIP[op].decode())]
                else:
                    if not isinstance(
                        node,
                        (
                            ast.Name,
                            ast.Constant,
                            ast.Attribute,
                            ast.Subscript,
                            ast.BinOp,
                            ast.Call,
                            ast.UnaryOp,
                        ),
                    ) or (isinstance(node, ast.Constant) and type(node.value) is not int):
                        continue
                    i = lines[line - 1] + node.col_offset
                    j = lines[node.end_lineno - 1] + node.end_col_offset
                    if j - i > 160 or node.end_lineno != line:
                        continue
                    text = data[i:j].decode()
                    if isinstance(node, ast.Constant):
                        if node.value.bit_length() > 128:
                            continue
                        variants = [(d, str(node.value + d)) for d in (1, -1)]
                    else:
                        if isinstance(node, (ast.BinOp, ast.UnaryOp)):
                            text = f"({text})"
                        variants = [(1, f"({text} + 1)"), (-1, f"({text} - 1)")]
                for shift, value in variants:
                    change = Change(path, line, i, j, value, role, same, shift)
                    key = i, j, value
                    if key not in seen or change.order() < seen[key].order():
                        seen[key] = change
        yield from seen.values()
    except (RecursionError, OverflowError):
        return


def proposals(base, source, *, lexical=False, changed_only=False):
    """Yield concrete parseable programs, modifying one expression on one path."""
    edits = [
        e
        for p in sorted(source)
        for e in changes(p, base[p], source[p])
        if not changed_only or not e.inherited
    ]
    for edit in sorted(edits, key=lambda m: m.order(lexical)):
        body = edit.apply(source[edit.path])
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                compile(body, edit.path, "exec", dont_inherit=True)
        except (SyntaxError, ValueError, OverflowError, RecursionError):
            continue
        yield edit, {**source, edit.path: body}


def queue(base, donors, *, lexical=False):
    """Alternate the two closest witnesses, skipping absent or exhausted streams."""
    streams = [proposals(base, tree, lexical=lexical) for _, tree in donors[:2]]
    for batch in itertools.zip_longest(*streams):
        for index, item in enumerate(batch):
            if item:
                yield donors[index][0], *item
