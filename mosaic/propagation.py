"""One-hop Python repairs suggested by multiple distinct failed implementations."""

from __future__ import annotations

import ast
import re
import warnings
from collections import Counter

from .analogy import simple


def _parse(text):
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            return ast.parse(text)
    except (SyntaxError, ValueError, RecursionError):
        return None


def _span(text, node):
    """Translate AST byte columns to the editor's character offsets."""
    lines = [0, *(m.end() for m in re.finditer(r"\r\n?|\n", text)), len(text)]

    def position(n, col):
        start = lines[n - 1]
        return start + len(text[start : lines[n]].encode()[:col].decode())

    return position(node.lineno, node.col_offset), position(node.end_lineno, node.end_col_offset)


def _arguments(fn):
    a = fn.args
    if not (a.defaults or a.kwonlyargs or a.vararg or a.kwarg):
        return [*a.posonlyargs, *a.args]
    return []


def _forwarders(modules):
    """Only direct module-level imports and exact, ordered forwarding."""
    for path, module in modules.items():
        imported = {}
        bindings = Counter()
        for node in module.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                bindings[node.name] += 1
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                for alias in node.names:
                    local = alias.asname or alias.name.split(".")[0]
                    bindings[local] += 1
                    if isinstance(node, ast.ImportFrom) and not node.level and node.module:
                        imported[local] = (node.module.replace(".", "/") + ".py", alias.name)
            else:
                bindings.update(
                    n.id
                    for n in ast.walk(node)
                    if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del))
                )
        for fn in module.body:
            if not isinstance(fn, ast.FunctionDef) or not (args := _arguments(fn)):
                continue
            body = fn.body[1:] if ast.get_docstring(fn) is not None else fn.body
            if len(body) != 1 or not isinstance(body[0], ast.Return):
                continue
            call = body[0].value
            if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Name)):
                continue
            name = call.func.id
            if (
                call.keywords
                or name not in imported
                or bindings[name] != 1
                or name in {a.arg for a in args}
                or len(args) != len(call.args)
                or not all(
                    isinstance(v, ast.Name) and u.arg == v.id for u, v in zip(args, call.args)
                )
            ):
                continue
            target, symbol = imported[name]
            if target in modules:
                definitions = [
                    f
                    for f in modules[target].body
                    if isinstance(f, ast.FunctionDef) and f.name == symbol
                ]
                if len(definitions) == 1 and len(_arguments(definitions[0])) == len(args):
                    yield path, args[-1], target, definitions[0]


def _defaults(space, modules, edits):
    from .edits import Edit

    for path, param, target, fn in _forwarders(modules):
        source = _arguments(fn)[-1]
        end = _span(space.base[target], source)[1]
        for b, e in edits:
            if not (
                e.path == target
                and e.start == e.end == end
                and re.fullmatch(r"[ \t]*=[ \t]*(?:None|True|False)", e.text)
            ):
                continue
            support = sorted({m for m in space.originals if m & b})
            if len(support) < 2:
                continue
            dst = _span(space.base[path], param)[1]
            yield (
                Edit(path, dst, dst, e.text),
                {
                    "kind": "forward",
                    "provider": b,
                    "support": support,
                    "source": target,
                    "destination": path,
                    "line": param.end_lineno,
                    "function": fn.name,
                    "parameter": source.arg,
                },
            )


def _guards(space, modules, edits):
    from .edits import Edit

    for path, module in modules.items():
        source = space.base[path]
        for fn in ast.walk(module):
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            params = {n.arg for n in ast.walk(fn.args) if isinstance(n, ast.arg)}
            guards = [
                n for n in fn.body if isinstance(n, ast.If) and len(n.body) == 1 and not n.orelse
            ]
            for i, first in enumerate(guards):
                old = first.body[0]
                if not isinstance(old, ast.Raise):
                    continue
                condition = first.test
                if isinstance(condition, ast.UnaryOp) and isinstance(condition.op, ast.Not):
                    condition = condition.operand
                if not isinstance(condition, ast.Name) or condition.id not in params:
                    continue
                start, end = _span(source, old)
                touched = sum(
                    b
                    for b, e in edits
                    if e.path == path and (start <= e.start < end or e.start < start < e.end)
                )
                support = sorted({m for m in space.originals if m & touched})
                if len(support) < 2:
                    continue
                for later in guards[i + 1 :]:
                    other = later.body[0]
                    if not (
                        ast.dump(first.test) == ast.dump(later.test)
                        and isinstance(other, ast.Return)
                        and other.lineno == other.end_lineno
                        and simple(other.value)
                        and all(
                            n.id in params for n in ast.walk(other.value) if isinstance(n, ast.Name)
                        )
                    ):
                        continue
                    left, right = _span(source, other)
                    yield (
                        Edit(path, start, end, source[left:right]),
                        {
                            "kind": "guard",
                            "path": path,
                            "from": other.lineno,
                            "to": old.lineno,
                            "support": support,
                        },
                    )


def alternatives(space, *, scoped=True):
    if len(set(space.originals)) < 2:
        return
    modules = {
        p: t for p, s in sorted(space.base.items()) if p.endswith(".py") and s and (t := _parse(s))
    }
    edits = [
        (b, e) for b, e in space.items.items() if not e.file and any(m & b for m in space.originals)
    ]
    yield from _defaults(space, modules, edits)
    yield from _guards(space, modules, edits)
    if scoped:
        from .guard_scope import alternatives as guards

        yield from guards(space, modules, edits)
    if space.project:
        from .projection import conversions

        yield from conversions(space, modules)
    if space.hooks:
        from .projection import hook_moves

        yield from hook_moves(space, modules, edits)
    if space.align:
        from .projection import alignments

        yield from alignments(space)
    if space.repeat_calls:
        from .projection import repeated_calls

        yield from repeated_calls(space, modules, edits)


def _explicit(space, mask, site):
    """Prefer an identity test of the actual sentinel over a truth-value test."""
    module = _parse(space.render(mask)[site["source"]])
    if not module:
        return False
    literal = space.items[site["provider"]].text.split("=")[1].strip()
    return any(
        isinstance(n, ast.Compare)
        and len(n.ops) == 1
        and isinstance(n.ops[0], (ast.Is, ast.IsNot))
        and isinstance(n.left, ast.Name)
        and n.left.id == site["parameter"]
        and isinstance(n.comparators[0], ast.Constant)
        and repr(n.comparators[0].value) == literal
        for fn in module.body
        if isinstance(fn, ast.FunctionDef) and fn.name == site["function"]
        for n in ast.walk(fn)
    )


def proposals(space, rows, incomplete, target, *, partial=True):
    from .edits import bits

    # A deferred check grants no support. It also cannot be the missing
    # behavior motivating a transfer. A separate measured improvement
    # remains usable after the user adds an unrelated check.
    evidence = (set(space.originals) | {0}) & rows.keys()
    if not partial:
        evidence.difference_update(incomplete)
    missing = target
    for m in evidence:
        missing &= ~(rows[m] | incomplete.get(m, 0))
    if space.project:
        from .projection import project

        yield from project(space, rows, incomplete, target, missing)
    for b, site in space.propagated.items():
        supporters = sorted(evidence.intersection(site["support"]))
        if len(supporters) < 2:
            continue
        if site["kind"] == "repeat_keyword":
            from .projection import repeat_proposal

            yield from repeat_proposal(space, b, site, rows, incomplete, supporters, target)
            continue
        if site["kind"] == "align":
            left, right = supporters
            # Rows include optimistic bits. A gain requires a measured
            # pass on one side and a measured failure on the other.
            a = rows[left] & ~incomplete.get(left, 0) & ~rows[right]
            c = rows[right] & ~incomplete.get(right, 0) & ~rows[left]
            choice = (left & right) | b
            if a and c and space.valid(choice) and space.parses(choice):
                yield choice, {"arm": "align", "edit": b, "voters": supporters, "gains": [a, c]}
            continue
        if site["kind"] == "scope":
            from .guard_scope import complementary

            proof = complementary(site, supporters, rows, incomplete)
            if proof and space.valid(b) and space.parses(b):
                yield b, {"arm": "scope", "edit": b, **proof}
            continue
        if not missing:
            continue
        if site["kind"] == "hook":
            if (
                any(m & site["origins"][0] for m in supporters)
                and space.valid(b)
                and space.parses(b)
            ):
                yield b, {"arm": "hook", "edit": b, "voters": supporters, "missing": missing}
            continue
        if site["kind"] == "lift":
            parent = site["anchor"]
            choice = space.overlay(parent, b)
            if parent in supporters and space.valid(choice) and space.parses(choice):
                yield (
                    choice,
                    {
                        "arm": "lift",
                        "anchor": parent,
                        "edit": b,
                        "voters": supporters,
                        "missing": missing,
                    },
                )
            continue
        if site["kind"] == "guard":
            parents = [0]
        else:

            def rank(m, site=site):
                change = sum(
                    e.end - e.start + len(e.text or "") for e in (space.items[i] for i in bits(m))
                )
                return (
                    -(rows[m] & ~incomplete.get(m, 0)).bit_count(),
                    not _explicit(space, m, site),
                    change,
                    m,
                )

            parents = sorted(
                (m for m in supporters if rows[m] & ~incomplete.get(m, 0) & ~rows[0]), key=rank
            )
        for parent in parents:
            choice = b | parent
            if space.valid(choice) and space.parses(choice):
                yield (
                    choice,
                    {
                        "arm": site["kind"],
                        "anchor": parent,
                        "edit": b,
                        "missing": missing,
                        "voters": supporters,
                    },
                )
