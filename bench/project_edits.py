"""Isolate repeated changes, lift proposed assignments, or drop competing writes."""

from __future__ import annotations

import ast
import itertools
import re
import textwrap
from collections import defaultdict
from dataclasses import replace

from mosaic.edits import bits
from mosaic.propagation import _parse

from .rebase import apply, parses


def statement(e):
    if e.file or e.start != e.end or not e.text or len(e.text) > 4096:
        return None
    module = _parse(textwrap.dedent(e.text))
    if module and len(module.body) == 1:
        return module.body[0]
    return None


def keyword(e):
    # A single complete keyword insertion with a literal value. Dismissing
    # punctuation lets the same edit match a first or a later argument.
    if not e.text or e.file or e.start != e.end or len(e.text) > 512:
        return None
    text = e.text.strip().strip(",").strip()
    if not re.match(r"^[a-zA-Z_]\w*\s*=", text):
        return None
    module = _parse("f(" + text + ")")
    if not module or len(module.body) != 1 or not isinstance(module.body[0], ast.Expr):
        return None
    call = module.body[0].value
    if isinstance(call, ast.Call) and not call.args and len(call.keywords) == 1:
        k = call.keywords[0]
        if k.arg and isinstance(k.value, ast.Constant):
            return e.path, k.arg, ast.dump(k.value)
    return None


def project_keyword(space, observed, target):
    groups = defaultdict(list)
    for m in observed:
        for b in bits(m):
            key = keyword(space.items[b])
            if key:
                groups[key].append((m, b))
    for pairs in groups.values():
        for (a, x), (b, y) in itertools.combinations(pairs, 2):
            if a == b or x == y or not (a & x & ~b and b & y & ~a):
                continue
            left, right = observed[a], observed[b]
            if left | right != target or not (left & ~right and right & ~left):
                continue
            if space.valid(x | y):
                yield space.render(x | y), [a, b], "keyword"


def guarded(node):
    if not isinstance(node, ast.If) or node.orelse or len(node.body) != 1:
        return None
    assign = node.body[0]
    if (
        not isinstance(assign, ast.Assign)
        or len(assign.targets) != 1
        or not isinstance(assign.targets[0], ast.Name)
    ):
        return None
    name = assign.targets[0].id
    if any(isinstance(x, ast.Name) and x.id == name for x in ast.walk(node.test)):
        return name


def lifted(e, node):
    body = node.body[0]
    if body.lineno != body.end_lineno or body.lineno <= node.test.end_lineno:
        return None
    lines = e.text.splitlines(keepends=True)
    prefix = lines[node.lineno - 1]
    indent = prefix[: len(prefix) - len(prefix.lstrip())]
    text = "".join(lines[: node.lineno - 1]) + indent + lines[body.lineno - 1].lstrip()
    result = replace(e, text=text)
    actual = statement(result)
    if actual and ast.dump(actual) == ast.dump(body):
        return result
    return None


def overwrites(space, m, nodes):
    fields = defaultdict(list)
    for b in bits(m):
        node = nodes[b]
        if not (isinstance(node, ast.Assign) and len(node.targets) == 1):
            continue
        dest = node.targets[0]
        if isinstance(dest, ast.Attribute) and isinstance(dest.value, ast.Name):
            fields[space.items[b].path, dest.attr].append((b, dest.value.id))
    for (path, attr), writes in fields.items():
        for b, owner in writes:
            if not any(other != owner for _, other in writes):
                continue
            # Some *other* change actually consumes this field. The
            # detector is a source hint, not a proof that values alias.
            if any(
                v.path == path
                and v.start > space.items[b].end
                and owner + "." + attr in (v.text or "")
                for v in (space.items[c] for c in bits(m))
            ):
                yield b


def project(space, observations, target, mode):
    parents = sorted(m for m in set(space.originals) if m and observations.get(m) is not None)
    if mode == "drop":
        for m in sorted(parents, key=lambda n: (-observations[n].bit_count(), n.bit_count(), n)):
            for b in bits(m):
                smaller = space.drop(m, b)
                if space.valid(smaller):
                    yield space.render(smaller), [m], "drop"
        return
    if mode == "guided":
        yield from project_keyword(space, {m: observations[m] for m in parents}, target)
        missing = target
        for r in observations.values():
            if r is not None:
                missing &= ~r
        if not missing:
            return
    nodes = {b: statement(space.items[b]) for m in parents for b in bits(m)}
    authors = defaultdict(set)
    for m in parents:
        for b in bits(m):
            if name := guarded(nodes[b]):
                authors[space.items[b].path, name].add(m)
    for m in parents:
        if mode == "guided":
            for b in overwrites(space, m, nodes):
                smaller = space.drop(m, b)
                if space.valid(smaller):
                    yield space.render(smaller), [m], "overwrite"
        for b in bits(m):
            node = nodes[b]
            name = guarded(node)
            if name is None:
                continue
            e = space.items[b]
            witness = sorted(authors[e.path, name] - {m})
            if mode == "guided":
                value = node.body[0].value
                if not witness or not (
                    isinstance(value, ast.Call)
                    and len(value.args) == 1
                    and not value.keywords
                    and isinstance(value.args[0], ast.Name)
                    and value.args[0].id == name
                ):
                    continue
            if replacement := lifted(e, node):
                proposal = apply(
                    space.base, [replacement if c == b else space.items[c] for c in bits(m)]
                )
                if parses(proposal):
                    yield proposal, [m, *witness] if mode == "guided" else [m], "lift"
