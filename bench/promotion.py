"""Combine a conversion, a failed use and an override across Python attempts.

Experimental search grammar for exposed tasks. No project or method names
other than the Python conversion protocol are specified by this module.
"""

from __future__ import annotations

import ast
import re
from collections import defaultdict
from dataclasses import dataclass
from textwrap import indent


def classes(root):
    seen = defaultdict(list)
    for node in root.body:
        if isinstance(node, ast.ClassDef):
            seen[node.name].append(node)
    return {k: v[0] for k, v in seen.items() if len(v) == 1}


def methods(cls):
    return {n.name: n for n in cls.body if isinstance(n, ast.FunctionDef)}


def specializations(module):
    entries = defaultdict(set)
    for fn in module.body:
        if not isinstance(fn, ast.FunctionDef) or len(fn.decorator_list) != 1:
            continue
        match fn.decorator_list[0]:
            case ast.Call(func=ast.Name(id=d), args=[ast.Name(id=l), ast.Name(id=r)], keywords=[]):
                if len(fn.args.args) == 2:
                    entries[d, fn.name].add((l, r))
    return entries


def operations(fn, conversion, dest):
    """Find a returned binary operation on the result of a conversion."""
    if len(fn.args.args) != 2:
        return
    a, b = (v.arg for v in fn.args.args)
    for n in ast.walk(fn):
        if not isinstance(n, ast.Return):
            continue
        match n.value:
            case ast.Call(
                func=ast.Attribute(
                    value=ast.Call(
                        func=ast.Attribute(value=ast.Name(id=x), attr=c),
                        args=[ast.Name(id=target)],
                        keywords=[],
                    ),
                    attr=op,
                ),
                args=[ast.Name(id=y)],
                keywords=[],
            ) if (x, c, target, y) == (a, conversion, dest, b):
                yield op


def accepts(fn, dest):
    if len(fn.args.args) != 2 or fn.decorator_list:
        return False
    for n in ast.walk(fn):
        match n:
            case ast.If(
                test=ast.Call(
                    func=ast.Name(id="isinstance"),
                    args=[ast.Name(id=v), ast.Name(id=kind)],
                    keywords=[],
                )
            ):
                if v == fn.args.args[1].arg and kind == dest:
                    return True
    return False


@dataclass(frozen=True)
class Promotion:
    path: str
    origin: str
    target: str
    conversion: str
    provider: str
    use: str | None
    override: str | None
    operation: str | None
    method: str | None
    registry: str
    decorator: str
    dispatch: str

    def converted(self, variable):
        return f"{variable}.{self.conversion}({self.target})"

    def handler(self, left):
        types = (self.origin, self.target) if left else (self.target, self.origin)
        x, y = ("value", "b") if left else ("a", "value")
        return (
            f"\n\n@{self.decorator}({types[0]}, {types[1]})\n"
            f"def {self.dispatch}(a, b):\n"
            f"    value = {self.converted('a' if left else 'b')}\n"
            f"    if isinstance(value, {self.target}) and not isinstance(value, {self.origin}):\n"
            f"        return {self.dispatch}({x}, {y})\n"
        )

    def assemble(self, base, inputs):
        """Materialize transfers and strong single-program controls separately."""
        text = base[self.path]
        end = classes(ast.parse(text))[self.origin].end_lineno
        lines = text.splitlines(True)
        donor = inputs[self.provider][self.path]
        provider = methods(classes(ast.parse(donor))[self.origin])[
            f"_eval_{self.conversion}_as_{self.target}"
        ]
        # Keep the original provider's physical lines, including its guard.
        block = "".join(donor.splitlines(True)[provider.lineno - 1 : provider.end_lineno])
        call = (
            f"def {self.method}(self, other):\n"
            f"    if isinstance(other, {self.target}):\n"
            f"        value = {self.converted('self')}\n"
            f"        if isinstance(value, {self.target}) and not isinstance(value, {self.origin}):\n"
            f"            return value.{self.operation}(other)\n"
        )
        promoted = base[self.registry] + self.handler(True) + self.handler(False)
        limit = (self.origin, self.target)
        mixed = []
        for path, code in inputs[self.provider].items():
            if path in (self.path, self.registry) or not path.endswith(".py") or base[path] == code:
                continue
            if any(
                limit in kinds and limit[::-1] in kinds
                for kinds in specializations(ast.parse(code)).values()
            ):
                mixed.append(path)

        def compose(override=False, dispatch=False, single=False):
            tree = base.copy()
            extra = "\n" + block.rstrip() + "\n"
            if override:
                extra += "\n" + indent(call, " " * provider.col_offset)
            tree[self.path] = "".join(lines[:end]) + extra + "".join(lines[end:])
            if dispatch:
                tree[self.registry] = promoted
            if single:
                for p in mixed:
                    tree[p] = inputs[self.provider][p]
            return tree

        if self.use is not None:
            yield "joint", compose(True, True)
            yield "override", compose(True)
        yield "dispatch", compose(dispatch=True)
        yield "provider", compose()
        if mixed:
            yield "single", compose(single=True)
            yield "single-dispatch", compose(dispatch=True, single=True)


def _routes(base, changed, single):
    for owner, classes_ in changed.items():
        for src, cls in classes_.items():
            if src not in base:
                continue
            existing = methods(base[src])
            for name, fn in methods(cls).items():
                m = re.fullmatch(r"_eval_(\w+)_as_([A-Z]\w*)", name)
                if not m or name in existing or fn.decorator_list or len(fn.args.args) != 1:
                    continue
                action, target = m.groups()
                if target not in base or src == target:
                    continue
                if not any(
                    isinstance(n, ast.Return)
                    and isinstance(n.value, ast.Call)
                    and isinstance(n.value.func, ast.Name)
                    and n.value.func.id == target
                    for n in ast.walk(fn)
                ):
                    continue
                if single:
                    yield src, target, action, owner, None, None, None, None
                    continue
                old_ops = {
                    op
                    for base_class in base.values()
                    for base_method in methods(base_class).values()
                    for op in operations(base_method, action, target)
                }
                for other, donor in changed.items():
                    if owner == other:
                        continue
                    ops = {
                        op
                        for c in donor.values()
                        for method in methods(c).values()
                        for op in operations(method, action, target)
                    }
                    for op in sorted(ops - old_ops):
                        selector = f"_eval_{op}"
                        if selector in existing:
                            continue
                        for third, candidates in changed.items():
                            if third in (owner, other) or src not in candidates:
                                continue
                            candidate = methods(candidates[src]).get(selector)
                            if candidate and accepts(candidate, target):
                                yield src, target, action, owner, other, third, op, selector


def discover(base, inputs, *, single=False):
    """Yield one lexically first provenance record per distinct visible route."""
    parsed = {p: ast.parse(s) for p, s in sorted(base.items()) if p.endswith(".py") and s}
    registered = {p: specializations(tree) for p, tree in parsed.items()}
    seen = set()
    for path, module in parsed.items():
        original = classes(module)
        if len(original) < 2:
            continue
        table = {}
        for key, tree in sorted(inputs.items()):
            value = tree[path]
            if value and value != base[path]:
                try:
                    table[key] = classes(ast.parse(value))
                except (ValueError, SyntaxError, RecursionError):
                    continue
        for route in _routes(original, table, single):
            x, y, action, _, _, _, op, selector = route
            for registry, items in registered.items():
                if registry == path:
                    continue
                for (deco, func), signatures in items.items():
                    if not {(x, x), (y, y)} <= signatures or {(x, y), (y, x)} & signatures:
                        continue
                    key = (path, x, y, action, op, selector, registry, deco, func)
                    if key not in seen:
                        seen.add(key)
                        yield Promotion(path, *route, registry, deco, func)
