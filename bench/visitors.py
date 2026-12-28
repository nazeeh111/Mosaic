"""Exploratory visitor transformations. Inspect source only, never import a program."""

from __future__ import annotations

import ast
import textwrap
import warnings
from collections import defaultdict
from dataclasses import dataclass


def key(node):
    return ast.dump(node, include_attributes=False)


def methods(source):
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            module = ast.parse(source)
    except (ValueError, SyntaxError, RecursionError):
        return {}
    result = {}
    for c in module.body:
        if not isinstance(c, ast.ClassDef):
            continue
        for f in c.body:
            if isinstance(f, ast.FunctionDef) and not f.decorator_list:
                a = f.args
                if len(a.args) == 2 and not (
                    a.posonlyargs or a.kwonlyargs or a.vararg or a.kwarg or a.defaults
                ):
                    result[c.name, f.name] = f
    return result


def call(node, method):
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == method
    )


def single_append(block):
    if len(block) == 1 and isinstance(block[0], ast.Expr):
        expr = block[0].value
        if call(expr, "append") and len(expr.args) == 1:
            return expr.args[0]
    return None


def loops(fn):
    for loop in fn.body:
        if (
            isinstance(loop, ast.For)
            and isinstance(loop.target, ast.Name)
            and isinstance(loop.iter, ast.Attribute)
            and ast.unparse(loop.iter.value) == fn.args.args[1].arg
        ):
            yield loop


def extraction(fn):
    """A parent handles a child by rendering its tail and attaching a token.

    Require a type test, a guard on the first member and reconstruction of
    exactly the same type with the same member's tail.
    """
    for loop in loops(fn):
        for branch in loop.body:
            if not isinstance(branch, ast.If) or not isinstance(branch.test, ast.BoolOp):
                continue
            cond = branch.test
            if not isinstance(cond.op, ast.And) or len(cond.values) != 2:
                continue
            test, guard = cond.values
            if not (
                isinstance(test, ast.Call)
                and ast.unparse(test.func) == "isinstance"
                and len(test.args) == 2
                and ast.unparse(test.args[0]) == loop.target.id
                and isinstance(test.args[1], ast.Name)
            ):
                continue
            kind = test.args[1].id
            seq = loop.target.id + "." + loop.iter.attr
            if not (
                isinstance(guard, ast.Compare)
                and len(guard.ops) == 1
                and isinstance(guard.ops[0], ast.Eq)
                and ast.unparse(guard.left) == seq + "[0]"
            ):
                continue
            try:
                ast.literal_eval(guard.comparators[0])
            except (ValueError, TypeError):
                continue
            value = single_append(branch.body)
            if not isinstance(value, ast.BinOp) or not isinstance(value.op, ast.Add):
                continue
            prefix = value.left
            # Rich renderers can wrap the token in a one-argument constructor.
            if (
                isinstance(prefix, ast.Call)
                and isinstance(prefix.func, ast.Name)
                and len(prefix.args) == 1
                and not prefix.keywords
            ):
                prefix = prefix.args[0]
            if (
                not isinstance(prefix, ast.Constant)
                or not isinstance(prefix.value, str)
                or not prefix.value
            ):
                continue
            tail = kind + "(*" + seq + "[1:])"
            if any(
                isinstance(c, ast.Call) and ast.unparse(c) == tail for c in ast.walk(value.right)
            ):
                yield kind, loop.iter.attr, ast.unparse(guard.comparators[0]), prefix.value


def child_edit(method, attribute, constant, token):
    """Specialize only the return expression that renders the same sequence."""
    stmt = method.body[-1]
    if not isinstance(stmt, ast.Return) or not call(stmt.value, "join"):
        return None
    seq = method.args.args[1].arg + "." + attribute
    references = [
        n for n in ast.walk(stmt.value) if isinstance(n, ast.Attribute) and ast.unparse(n) == seq
    ]
    if len(references) != 1:
        return None
    expr = ast.unparse(stmt.value)
    if expr.count(seq) != 1:
        return None
    short = expr.replace(seq, seq + "[1:]")
    return (
        stmt,
        f"if len({seq}) > 1 and {seq}[0] == {constant}:\n    return {token!r} + {short}\n{ast.unparse(stmt)}",
    )


def textual(fn, token):
    return (
        any(
            call(c, "startswith")
            and len(c.args) == 1
            and isinstance(c.args[0], ast.Constant)
            and c.args[0].value == token
            for c in ast.walk(fn)
        )
        and isinstance(fn.body[-1], ast.Return)
        and any(call(c, "join") for c in ast.walk(fn.body[-1]))
    )


def rich(fn, source):
    """Match the donor's reducer to a plain positional call seen in base."""
    final = fn.body[-1]
    if not isinstance(final, ast.Return) or not isinstance(final.value, ast.Call):
        return None
    op = final.value
    if not (
        isinstance(op.func, ast.Attribute)
        and len(op.args) == 1
        and isinstance(op.args[0], ast.Starred)
        and isinstance(op.args[0].value, ast.Name)
    ):
        return None
    supported = any(
        isinstance(c, ast.Call)
        and key(c.func) == key(op.func)
        and not c.keywords
        and len(c.args) == 1
        and isinstance(c.args[0], ast.Starred)
        for c in ast.walk(ast.parse(source))
    )
    if not supported:
        return None
    for loop in loops(fn):
        for cond in loop.body:
            if not isinstance(cond, ast.If):
                continue
            while len(cond.orelse) == 1 and isinstance(cond.orelse[0], ast.If):
                cond = cond.orelse[0]
            fallback = single_append(cond.orelse)
            if (
                isinstance(fallback, ast.Call)
                and isinstance(fallback.func, ast.Attribute)
                and ast.unparse(fallback.func.value) == fn.args.args[0].arg
                and len(fallback.args) == 1
                and ast.unparse(fallback.args[0]) == loop.target.id
                and not fallback.keywords
                and ast.unparse(cond.orelse[0].value.func.value) == op.args[0].value.id
            ):
                items = (
                    f"[{ast.unparse(fallback)} for {loop.target.id} in {ast.unparse(loop.iter)}]"
                )
                return f"return {ast.unparse(op.func)}(*{items})"
    return None


@dataclass(frozen=True)
class Change:
    role: str
    path: str
    function: str
    start: int
    stop: int
    source: str
    owner: str


def change(text, path, fn, node, replacement, role, owner):
    start = node.lineno
    stop = fn.end_lineno
    indent = " " * node.col_offset
    original = text.splitlines(keepends=True)
    if not original[start - 1].startswith(indent):
        raise ValueError("not a standalone statement")
    newline = "\r\n" if original[start - 1].endswith("\r\n") else "\n"
    lines = textwrap.indent(replacement, indent).splitlines()
    body = newline.join(lines) + newline
    return Change(role, path, fn.name, start, stop, body, owner)


def fragments(base, inputs):
    original = {p: methods(text) for p, text in base.items() if p.endswith(".py") and text}
    handlers = defaultdict(list)
    for owner, tree in sorted(inputs.items()):
        for path, lookup in original.items():
            if tree[path] == base[path] or not tree[path]:
                continue
            for signature, fn in methods(tree[path]).items():
                old = lookup.get(signature)
                if old and key(old) != key(fn) and key(old.args) == key(fn.args):
                    handlers[fn.name].append((owner, path, signature[0], fn))
    offers = {}
    for name, family in sorted(handlers.items()):
        if len({h[0] for h in family}) < 2:
            continue
        for owner, path, cls, fn in family:
            for kind, attr, const, token in extraction(fn):
                for (c, local), child in original[path].items():
                    if (
                        c != cls
                        or not local.endswith(kind)
                        or not local[: -len(kind)]
                        or not name.startswith(local[: -len(kind)])
                    ):
                        continue
                    parent = original[path][cls, name]
                    if any(call(n, "join") for n in ast.walk(parent)):
                        rewrite = child_edit(child, attr, const, token)
                        if not rewrite:
                            continue
                        stmt, new = rewrite
                        offers[path, local] = change(
                            base[path], path, child, stmt, new, "child", owner
                        )
                        for peer, _, _, variant in family:
                            if (
                                peer != owner
                                and key(variant.args) == key(parent.args)
                                and textual(variant, token)
                            ):
                                new = ast.unparse(variant.body)
                                offers[path, name] = change(
                                    base[path], path, parent, parent.body[0], new, "text", peer
                                )
                                break
                    else:
                        new = rich(fn, base[path])
                        if new:
                            offers[path, name] = change(
                                base[path], path, parent, parent.body[0], new, "structured", owner
                            )
    return list(offers.values())


def render(base, changes):
    result = base.copy()
    for path in sorted({v.path for v in changes}):
        lines = base[path].splitlines(keepends=True)
        end = len(lines)
        for edit in sorted((v for v in changes if v.path == path), key=lambda v: -v.start):
            if edit.stop > end:
                raise ValueError("overlapping replacements")
            lines[edit.start - 1 : edit.stop] = [edit.source]
            end = edit.start - 1
        result[path] = "".join(lines)
        compile(result[path], path, "exec", dont_inherit=True)
    return result
