"""Experimental substitution of independent values into a forward array read.

An available rule must cover the requested index on every possible path.
Recognition is intentionally narrow. The proposed program still needs tests.
"""

from __future__ import annotations

import ast
from copy import deepcopy
from dataclasses import dataclass


@dataclass
class Loop:
    source: str
    index: str
    array: str
    count: str
    seed: int
    node: ast.For
    closed: ast.expr
    opens: list[ast.Subscript]
    history: int


def natural(expr):
    return isinstance(expr, ast.Constant) and type(expr.value) is int and 0 <= expr.value <= 128


def name(expr, expected):
    return isinstance(expr, ast.Name) and expr.id == expected


def append(body, array):
    match body:
        case [
            ast.Expr(
                value=ast.Call(
                    func=ast.Attribute(value=ast.Name(id=a), attr="append"), args=[v], keywords=[]
                )
            )
        ] if a == array:
            return v


def formula(expr, index):
    if name(expr, index) or natural(expr):
        return True
    if not isinstance(expr, ast.BinOp) or not formula(expr.left, index):
        return False
    if isinstance(expr.op, (ast.Add, ast.Sub, ast.Mult)):
        return formula(expr.right, index)
    return (
        isinstance(expr.op, (ast.Div, ast.FloorDiv, ast.Mod))
        and natural(expr.right)
        and expr.right.value > 0
    )


def recognize(source):
    try:
        module = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError):
        return
    match module.body:
        case [
            ast.FunctionDef(
                args=ast.arguments(
                    posonlyargs=[],
                    args=[ast.arg(arg=count)],
                    vararg=None,
                    kwarg=None,
                    kwonlyargs=[],
                ),
                decorator_list=[],
                body=body,
                name=fn,
            )
        ] if fn != "range":
            pass
        case _:
            return
    if ast.get_docstring(module.body[0]) is not None:
        body = body[1:]
    while (
        body
        and isinstance(body[0], ast.If)
        and len(body[0].body) == 1
        and isinstance(body[0].body[0], ast.Return)
    ):
        guard = body[0]
        if guard.orelse and len(body) > 1:
            return
        body = guard.orelse or body[1:]
    match body:
        case [
            ast.Assign(targets=[ast.Name(id=array)], value=ast.List(elts=seed)),
            ast.For(
                target=ast.Name(id=index),
                iter=ast.Call(func=ast.Name(id="range"), args=[first, stop], keywords=[]),
                body=[ast.If(test=test, body=yes, orelse=no)],
                orelse=[],
            ) as loop,
            ast.Return(value=ast.Name(id=result)),
        ] if result == array and len({index, array, count, "range"}) == 4:
            pass
        case _:
            return
    if not (natural(first) and first.value == len(seed) and all(map(natural, seed))):
        return
    if not (
        name(stop, count)
        or isinstance(stop, ast.BinOp)
        and name(stop.left, count)
        and isinstance(stop.op, (ast.Add, ast.Sub))
        and natural(stop.right)
    ):
        return
    match test:
        case ast.Compare(
            left=ast.BinOp(left=ast.Name(id=x), op=ast.Mod(), right=m),
            ops=[ast.Eq() | ast.NotEq()],
            comparators=[r],
        ) if x == index and natural(m) and natural(r) and r.value < m.value and m.value >= 2:
            residues = {r.value}
            other = set(range(m.value)) - residues
            if isinstance(test.ops[0], ast.NotEq):
                residues, other = other, residues
        case _:
            return
    left, right = append(yes, array), append(no, array)
    if left is None or right is None:
        return
    if formula(left, index):
        left, right = right, left
        residues, other = other, residues
    if not formula(right, index):
        return
    history = 0
    opens = []
    todo = [left]
    while todo:
        node = todo.pop()
        match node:
            case ast.Subscript(
                value=ast.Name(id=a), slice=ast.BinOp(left=ast.Name(id=i), op=op, right=k)
            ) if a == array and i == index and natural(k) and k.value > 0:
                if isinstance(op, ast.Sub):
                    history = max(history, k.value)
                elif isinstance(op, ast.Add) and all(
                    (j + k.value) % m.value in other for j in residues
                ):
                    opens.append(node)
                else:
                    return
            case ast.BinOp(op=ast.Add() | ast.Mult() | ast.Sub()):
                todo.extend([node.left, node.right])
            case _ if formula(node, index):
                pass
            case _:
                return
    if opens and len(opens) <= 4 and history <= len(seed):
        return Loop(source, index, array, count, len(seed), loop, right, opens, history)


class Substitute(ast.NodeTransformer):
    def __init__(self, mapping):
        self.mapping = mapping

    def visit_Name(self, node):
        return deepcopy(self.mapping.get(node.id, node))


def render(host, provider, *, inline=True, endpoint=False, division=False):
    if host.seed < provider.history:
        return
    block = deepcopy(provider.node)
    if inline:
        # Locations refer to the original loop. Replace each forward
        # access by the closed formula with its own index substituted.
        subs = {
            (r.lineno, r.col_offset): Substitute({provider.index: r.slice}).visit(
                deepcopy(provider.closed)
            )
            for r in provider.opens
        }

        class Forward(ast.NodeTransformer):
            def visit_Subscript(self, node):
                return subs.get((node.lineno, node.col_offset), node)

        block = Forward().visit(block)
    if division:
        for node in ast.walk(block):
            if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.FloorDiv, ast.Div)):
                node.op = ast.Div() if isinstance(node.op, ast.FloorDiv) else ast.FloorDiv()
    if endpoint:
        stop = block.iter.args[1]
        block.iter.args[1] = (
            stop.left
            if isinstance(stop, ast.BinOp)
            else ast.BinOp(left=stop, op=ast.Add(), right=ast.Constant(1))
        )
    block.iter.args[0] = ast.Constant(host.seed)

    class Align(ast.NodeTransformer):
        def visit_Name(self, node):
            node.id = {
                provider.index: host.index,
                provider.count: host.count,
                provider.array: host.array,
            }.get(node.id, node.id)
            return node

    block = Align().visit(block)
    lines = host.source.splitlines(keepends=True)
    prefix = lines[host.node.lineno - 1][: host.node.col_offset]
    if prefix.strip():
        return
    replacement = "\n".join(prefix + line for line in ast.unparse(block).splitlines()) + "\n"
    return (
        "".join(lines[: host.node.lineno - 1])
        + replacement
        + "".join(lines[host.node.end_lineno :])
    )


def lift(source):
    """Move a loop's rejection to a count or its endpoint to an output filter.

    These are hypotheses about intent, not semantics-preserving rewrites.
    Study inputs have already passed the normalized AST filter.
    """
    fn = ast.parse(source).body[0]
    if len(fn.args.args) != 1:
        return
    arg = fn.args.args[0].arg
    body = fn.body
    while len(body) == 1 and isinstance(body[0], ast.If) and body[0].orelse:
        body = body[0].orelse
    if len(body) < 2 or not isinstance(body[-1], ast.Return) or not isinstance(body[-2], ast.For):
        return
    loop = body[-2]
    if loop.orelse or not isinstance(loop.target, ast.Name):
        return
    last = body[-1]
    index = loop.target.id
    if index == arg:
        return
    match loop.body, last.value:
        case [
            ast.If(test=test, body=[ast.Return(value=ast.Constant(value=False))], orelse=[])
        ], ast.Constant(value=True):
            expr = f"sum(1 for {index} in {ast.unparse(loop.iter)} if {ast.unparse(test)}) <= 1"
            body[-2:] = [ast.Return(value=ast.parse(expr, mode="eval").body)]
            yield "count", ast.unparse(fn) + "\n"
        case _, ast.Name(id=result):
            if not (
                isinstance(loop.iter, ast.Call)
                and name(loop.iter.func, "range")
                and any(name(n, arg) for n in ast.walk(loop.iter))
                and any(
                    isinstance(n, ast.Expr) and name(append([n], result), index)
                    for n in ast.walk(loop)
                )
            ):
                return
            for op in ("<", "<="):
                expr = f"[{index} for {index} in {result} if {index} {op} {arg}]"
                last.value = ast.parse(expr, mode="eval").body
                yield "filter" + op, ast.unparse(fn) + "\n"


def rules(method, ranked):
    if method == "lift":
        for key, source in ranked:
            for kind, program in lift(source):
                yield [kind, key], program
        return
    loops = [(k, loop) for k, src in ranked if (loop := recognize(src))]
    for key, host in loops:
        if method in ("retime", "tune"):
            settings = [(False, False)]
            if method == "tune":
                settings.extend([(True, False), (False, True), (True, True)])
            for end, div in settings:
                yield [method, key, end, div], render(host, host, endpoint=end, division=div)
        elif method in ("splice", "combine"):
            for peer, provider in loops:
                if peer != key:
                    yield [method, key, peer], render(host, provider, inline=method == "combine")
        else:
            raise ValueError("unknown rule")
