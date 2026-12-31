"""Use smaller parts of an attempted fix, with their original source coordinates."""

from __future__ import annotations

import ast
import itertools
import re
import textwrap
from bisect import bisect_right
from collections import Counter, defaultdict
from dataclasses import replace

from .analogy import _locations
from .edits import bits, edits
from .propagation import _parse


def alignments(space):
    """Exchange a local change inside otherwise conflicting replacements.

    Work in the donor's coordinates only if both inputs agree on every
    other edit. Differencing against the repository can hide all local
    alternatives when both workers add the same block or create a file.
    """
    parents = sorted(set(space.originals))
    if len(parents) > 128:
        return
    compared = 0
    for a, b in itertools.combinations(parents, 2):
        x, y = a & ~b, b & ~a
        if x.bit_count() != 1 or y.bit_count() != 1:
            continue
        left, right = space.items[x], space.items[y]
        if (
            not left.text
            or not right.text
            or max(len(left.text), len(right.text)) > 4096
            or replace(left, text=right.text) != right
        ):
            continue
        compared += 1
        if compared > 64:
            return
        for here, other in ((x, y), (y, x)):
            host, donor = space.items[here], space.items[other]
            delta = list(edits(host.path, host.text, donor.text))
            if not 2 <= len(delta) <= 8:
                continue
            for part in delta:
                if not part.text.strip():
                    continue
                text = host.text[: part.start] + part.text + host.text[part.end :]
                if text in (host.text, donor.text):
                    continue
                yield (
                    replace(host, text=text),
                    {
                        "kind": "align",
                        "support": [a, b],
                        "origins": [here, other],
                        "span": [part.start, part.end],
                    },
                )


def _statement(edit):
    if edit.start != edit.end or not edit.text or len(edit.text) > 4096:
        return None
    module = _parse(textwrap.dedent(edit.text))
    if module and len(module.body) == 1:
        return module.body[0]
    return None


def _lift(edit, node):
    """Promote a unary conversion. Check byte slicing against the original AST."""
    body = node.body[0]
    value = body.value
    target = body.targets[0].id
    if not (
        body.lineno == body.end_lineno
        and body.lineno > node.test.end_lineno
        and isinstance(value, ast.Call)
        and len(value.args) == 1
        and not value.keywords
        and isinstance(value.args[0], ast.Name)
        and value.args[0].id == target
    ):
        return None
    lines = edit.text.splitlines(keepends=True)
    header = lines[node.lineno - 1]
    indent = header[: len(header) - len(header.lstrip())]
    kept = "".join(lines[: node.lineno - 1]) + indent + lines[body.lineno - 1].lstrip()
    candidate = replace(edit, text=kept)
    parsed = _statement(candidate)
    if parsed and ast.dump(parsed) == ast.dump(body):
        return candidate
    return None


def conversions(space, modules):
    """A different attempt must have independently targeted the same variable."""
    functions = {}
    for path, module in modules.items():
        functions[path] = (
            [m.end() for m in re.finditer(r"\r\n?|\n", space.base[path])],
            sorted(
                (n.end_lineno - n.lineno, n.lineno, n.end_lineno)
                for n in ast.walk(module)
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
            ),
        )
    groups = defaultdict(list)
    for parent in sorted(set(space.originals)):
        for b in bits(parent):
            e = space.items[b]
            if e.file or e.path not in functions:
                continue
            node = _statement(e)
            if not (isinstance(node, ast.If) and not node.orelse and len(node.body) == 1):
                continue
            body = node.body[0]
            if not (
                isinstance(body, ast.Assign)
                and len(body.targets) == 1
                and isinstance(body.targets[0], ast.Name)
            ):
                continue
            name = body.targets[0].id
            if any(isinstance(n, ast.Name) and n.id == name for n in ast.walk(node.test)):
                lines, ranges = functions[e.path]
                line = 1 + bisect_right(lines, e.start)
                owner = next((lo for _, lo, hi in ranges if lo <= line <= hi), None)
                if owner is not None:
                    groups[e.path, owner, name].append((parent, b, node))
    for (_, _, name), group in groups.items():
        for parent, b, node in group:
            others = sorted(
                {p for p, other, _ in group if p != parent and not p & b and not parent & other}
            )
            if others and (edit := _lift(space.items[b], node)):
                yield (
                    edit,
                    {
                        "kind": "lift",
                        "origins": [b],
                        "anchor": parent,
                        "support": [parent, *others],
                        "name": name,
                    },
                )


def _keyword(text, edit):
    if edit.start != edit.end or not edit.text or len(edit.text) > 512:
        return None
    # Only compare insertions in calls to the same simple dotted name.
    before = text[max(0, edit.start - 1024) : edit.start]
    site = re.search(r"([\w.]+)\([^()\n]*$", before)
    if not site:
        return None
    value = edit.text.strip().strip(",").strip()
    parsed = _parse("f(" + value + ")")
    if not parsed or len(parsed.body) != 1 or not isinstance(parsed.body[0], ast.Expr):
        return None
    call = parsed.body[0].value
    if isinstance(call, ast.Call) and not call.args and len(call.keywords) == 1:
        k = call.keywords[0]
        if k.arg and isinstance(k.value, ast.Constant):
            return (edit.path, site[1], k.arg, ast.dump(k.value))
    return None


def repeated_calls(space, modules, edits):
    """Two writes to the same destination inside one function, using the same callee."""
    from .edits import Edit
    from .propagation import _span

    def named(expr):
        return isinstance(expr, ast.Name) or (
            isinstance(expr, ast.Attribute) and isinstance(expr.value, ast.Name)
        )

    def calls(owner):
        stack = list(owner.body)
        while stack:
            node = stack.pop()
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            if (
                isinstance(node, ast.Assign)
                and len(node.targets) == 1
                and isinstance(node.value, ast.Call)
                and named(node.targets[0])
                and named(node.value.func)
                and node.value.lineno == node.value.end_lineno
            ):
                yield (ast.dump(node.targets[0]), ast.dump(node.value.func)), node.value
            stack.extend(ast.iter_child_nodes(node))

    for path, module in modules.items():
        source = space.base[path]
        offers = {}
        local = [(b, e) for b, e in edits if e.path == path]
        for b, e in local:
            key = _keyword(source, e)
            if not key or "\n" in e.text or "\r" in e.text:
                continue
            support = sorted({m for m in space.originals if m & b})
            if len(support) < 2:
                continue
            value = e.text.strip().strip(",").strip()
            code = "f(" + value + ")"
            node = _parse(code).body[0].value.keywords[0]
            if ast.get_source_segment(code, node) == value:
                offers.setdefault(e.start, []).append((b, support, key[2], value))
        if not offers:
            continue
        # Avoid rescanning the entire source for every unrelated repeated call.
        ends = [m.end() for m in re.finditer(r"\r\n?|\n", source)]
        lines = {1 + bisect_right(ends, start) for start in offers}
        for fn in ast.walk(module):
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            groups = defaultdict(list)
            for key, call in calls(fn):
                groups[key].append(call)
            for group in groups.values():
                if len(group) != 2:
                    continue
                for src, dst in itertools.permutations(group):
                    if src.end_lineno not in lines:
                        continue
                    at = _span(source, src)[1] - 1
                    if at not in offers or any(k.arg is None for k in src.keywords):
                        continue
                    left, end = _span(source, dst)
                    if any(left <= e.start < end or e.start < left < e.end for _, e in local):
                        continue
                    if any(isinstance(a, (ast.Starred, ast.GeneratorExp)) for a in dst.args):
                        continue
                    insert = end - 1
                    comma = bool(dst.args or dst.keywords) and not source[
                        left:insert
                    ].rstrip().endswith(",")
                    for b, support, keyword, value in offers[at]:
                        if any(k.arg in (None, keyword) for k in [*src.keywords, *dst.keywords]):
                            continue
                        yield (
                            Edit(path, insert, insert, (", " if comma else "") + value),
                            {
                                "kind": "repeat_keyword",
                                "path": path,
                                "from": src.lineno,
                                "to": dst.lineno,
                                "keyword": keyword,
                                "support": support,
                                "provider": b,
                            },
                        )


def repeat_proposal(space, bit, site, rows, unknown, supporters, target):
    """The same keyword survived in two versions with opposite gains."""
    mask = site["provider"] | bit
    if not space.valid(mask) or not space.parses(mask):
        return
    for a, b in itertools.islice(itertools.combinations(supporters, 2), 4096):
        x, y = rows[a] & ~unknown.get(a, 0), rows[b] & ~unknown.get(b, 0)
        left = x & ~(rows[b] | unknown.get(b, 0) | rows[0])
        right = y & ~(rows[a] | unknown.get(a, 0) | rows[0])
        if left and right and (x | y) == target:
            yield (
                mask,
                {"arm": "repeat_keyword", "edit": bit, "sources": [a, b], "gains": [left, right]},
            )
            return


def _overwrites(space, mask):
    # A diff can insert just "obj." before an unchanged field name.
    # Find the later read in the rendered tree, not the fragment text.
    writes = defaultdict(list)
    for b in bits(mask):
        e = space.items[b]
        if e.file or not e.path.endswith(".py"):
            continue
        node = _statement(e)
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            dest = node.targets[0]
            if isinstance(dest, ast.Attribute) and isinstance(dest.value, ast.Name):
                writes[e.path, dest.attr].append((b, dest.value.id))
    for (path, name), sites in writes.items():
        if len({owner for _, owner in sites}) < 2:
            continue
        text = space.render(mask)[path]
        module = _parse(text)
        if not module:
            continue
        edits = [space.items[b] for b in bits(mask & space.paths[path])]
        spans, changed = _locations(text, edits)
        offsets = [m.end() for m in re.finditer(rb"\r\n?|\n", text.encode())]
        starts = {e: 1 + bisect_right(offsets, start) for e, start, _ in spans}
        for b, owner in sites:
            line = starts.get(space.items[b])
            if line and any(
                isinstance(n, ast.Attribute)
                and isinstance(n.ctx, ast.Load)
                and n.lineno > line
                and n.lineno in changed
                and n.attr == name
                and isinstance(n.value, ast.Name)
                and n.value.id == owner
                for n in ast.walk(module)
            ):
                yield b


def project(space, rows, unknown, target, missing):
    parents = sorted(m for m in set(space.originals) if m and m in rows)
    groups = defaultdict(list)
    for m in parents:
        for b in bits(m):
            e = space.items[b]
            if e.path.endswith(".py") and not e.file and (key := _keyword(space.base[e.path], e)):
                groups[key].append((m, b))
    for group in groups.values():
        for (a, x), (b, y) in itertools.islice(itertools.combinations(group, 2), 4096):
            if a & y or b & x:
                continue
            left, right = rows[a] & ~unknown.get(a, 0), rows[b] & ~unknown.get(b, 0)
            if (
                (left | right) == target
                and left & ~rows[b]
                and right & ~rows[a]
                and space.valid(x | y)
                and space.parses(x | y)
            ):
                yield x | y, {"arm": "keyword", "sources": [a, b], "keep": [x, y]}
    if missing:
        for m in parents:
            for b in _overwrites(space, m):
                choice = space.drop(m, b)
                if space.valid(choice) and space.parses(choice):
                    yield choice, {"arm": "overwrite", "anchor": m, "remove": b, "missing": missing}


def _call(stmt, receiver):
    match stmt:
        case ast.Expr(value=ast.Call(func=ast.Attribute(value=ast.Name(id=obj))) as call) if (
            obj == receiver
        ):
            return call
    return None


def _operation(text, owner, arg, fields):
    """One literal operation, optionally guarded by an existing class field."""
    module = _parse(textwrap.dedent(text))
    if not module or len(module.body) != 1:
        return None
    stmt = module.body[0]
    guarded = False
    match stmt:
        case ast.If(
            test=ast.Attribute(value=ast.Name(id=obj), attr=field), body=[effect], orelse=[]
        ):
            if obj != owner or field not in fields:
                return None
            stmt = effect
            guarded = True
    call = _call(stmt, arg)
    if not call or not call.args or not all(isinstance(n, ast.Constant) for n in call.args):
        return None
    first = call.args[0].value
    if isinstance(first, str) and all(
        k.arg and isinstance(k.value, ast.Constant) for k in call.keywords
    ):
        return (call.func.attr, first), guarded
    return None


def _dispatch(fns, owner, arg, hook, method):
    """Accept a standalone dispatch after operations on the same object."""
    for fn in fns:
        args = fn.args.posonlyargs + fn.args.args
        if not args or args[0].arg != owner:
            continue
        previous = False
        for stmt in fn.body:
            if (other := _call(stmt, arg)) and other.func.attr == method:
                previous = True
            call = _call(stmt, owner)
            if not call or call.func.attr != hook:
                continue
            if not previous or len(call.args) != 1 or call.keywords:
                return None
            if not isinstance(call.args[0], ast.Name) or call.args[0].id != arg:
                return None
            return stmt
    return None


def hook_moves(space, modules, changes):
    """Preserve an agreed effect before a subclass can replace the empty hook."""
    from .propagation import _arguments

    origins = defaultdict(list)
    for bit, e in changes:
        source = space.base[e.path]
        if (
            not source
            or not e.text
            or len(e.text) > 4096
            or source[e.start : e.end].strip() != "pass"
        ):
            continue
        # A single-line replacement is tokenized. A multi-line block
        # includes its indentation and newline. Rebuild the physical line
        # before comparing or transferring these two representations.
        start = source.rfind("\n", 0, e.start) + 1
        stop = source.find("\n", e.start) + 1 or len(source)
        if stop >= e.end and source[start:stop].strip() == "pass":
            replacement = source[start : e.start] + e.text + source[e.end : stop]
            if not replacement.endswith("\n"):
                replacement += "\r\n" if "\r\n" in source else "\n"
            origins[e.path, start].append((bit, replace(e, text=replacement)))
    if not origins:
        return
    for path, module in modules.items():
        if not any(p == path for p, _ in origins):
            continue
        text = space.base[path]
        starts = [0, *(m.end() for m in re.finditer(r"\r\n?|\n", text))]
        for cls in module.body:
            if not isinstance(cls, ast.ClassDef):
                continue
            fields = {
                a.id
                for n in cls.body
                if isinstance(n, ast.Assign)
                for a in n.targets
                if isinstance(a, ast.Name)
            }
            fns = [n for n in cls.body if isinstance(n, ast.FunctionDef) and not n.decorator_list]
            # Include calls inside returns, branches and decorated methods
            # when ruling out a second dispatch. Only one may be relocated.
            calls = Counter(
                (n.func.value.id, n.func.attr)
                for n in ast.walk(cls)
                if isinstance(n, ast.Call)
                and isinstance(n.func, ast.Attribute)
                and isinstance(n.func.value, ast.Name)
            )
            for hook in fns:
                args = _arguments(hook)
                body = hook.body[1:] if ast.get_docstring(hook) is not None else hook.body
                if len(args) != 2 or len(body) != 1 or not isinstance(body[0], ast.Pass):
                    continue
                owner, arg = (a.arg for a in args)
                if calls[owner, hook.name] != 1:
                    continue
                variants = defaultdict(list)
                for bit, e in origins.get((path, starts[body[0].lineno - 1]), ()):
                    operation = _operation(e.text, owner, arg, fields)
                    if operation:
                        key, guarded = operation
                        variants[key].append((not guarded, bit, e))
                for (method, _), group in variants.items():
                    if len(group) < 2:
                        continue
                    dest = _dispatch(fns, owner, arg, hook.name, method)
                    if not dest or dest.col_offset != body[0].col_offset:
                        continue
                    pos = starts[dest.lineno - 1]
                    support = sorted(
                        {m for m in space.originals if any(m & b for _, b, _ in group)}
                    )
                    for _, bit, edit in sorted(group):
                        indent = edit.text[: len(edit.text) - len(edit.text.lstrip(" \t"))]
                        if indent == text[pos : pos + dest.col_offset]:
                            yield (
                                replace(edit, start=pos, end=pos),
                                {
                                    "kind": "hook",
                                    "origins": [bit],
                                    "support": support,
                                    "path": path,
                                    "from": body[0].lineno,
                                    "to": dest.lineno,
                                    "preserve": [
                                        starts[hook.lineno - 1],
                                        starts[hook.end_lineno]
                                        if hook.end_lineno < len(starts)
                                        else len(text),
                                    ],
                                },
                            )
