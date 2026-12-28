"""Use smaller parts of an attempted fix, with their original source coordinates."""

from __future__ import annotations

import ast
import itertools
import re
import textwrap
from bisect import bisect_right
from collections import defaultdict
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
