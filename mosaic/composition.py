"""Move one independently observed operation between competing Python bodies."""

from __future__ import annotations

import ast
import itertools
import re
from collections import Counter, defaultdict
from dataclasses import dataclass

from .edits import Edit, bits
from .propagation import _parse, _span

# Bound both syntax work and the code included in the local report.
MAX_FILE = 32_768
MAX_PROPOSALS = 48


@dataclass(frozen=True)
class Rule:
    kind: str
    key: str
    text: str
    line: int
    start: int
    end: int


@dataclass
class Body:
    source: str
    mask: int
    line: int
    rules: list[Rule]


def _rules(text, fn, body):
    args = {a.arg for a in (*fn.args.posonlyargs, *fn.args.args, *fn.args.kwonlyargs)}
    nodes = list(ast.walk(ast.Module(body=body, type_ignores=[])))
    if any(
        isinstance(
            n,
            (
                ast.FunctionDef,
                ast.AsyncFunctionDef,
                ast.ClassDef,
                ast.Lambda,
                ast.Yield,
                ast.YieldFrom,
                ast.NamedExpr,
            ),
        )
        for n in nodes
    ):
        return
    # A comprehension or local assignment can hide the original parameter.
    bound_names = {n.id for n in nodes if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
    stable = args - bound_names
    # A leading early return can be moved without taking the other arm.
    # Only take a condition and result that need no earlier assignments.
    for stmt in body[:4]:
        if not isinstance(stmt, ast.If):
            break
        if len(stmt.body) == 1 and isinstance(stmt.body[0], ast.Return):
            first = stmt.body[0]
            term = ast.If(test=stmt.test, body=[first], orelse=[])
            used = {n.id for n in ast.walk(term) if isinstance(n, ast.Name)}
            bound = {
                n.id
                for child in ast.walk(term)
                if isinstance(child, ast.comprehension)
                for n in ast.walk(child.target)
                if isinstance(n, ast.Name)
            }
            if used <= args | bound | {"len", "range", "sorted", "abs", "sum", "min", "max"}:
                a, _ = _span(text, stmt)
                _, b = _span(text, first)
                yield Rule("guard", "", text[a:b], stmt.lineno, a, b)
        if stmt.orelse:
            break
    for node in nodes:
        if isinstance(node, ast.Call) and not node.keywords:
            call = node.func
            arg = None
            if (
                isinstance(call, ast.Attribute)
                and call.attr
                in {"lower", "upper", "strip", "lstrip", "rstrip", "casefold", "replace"}
                and all(isinstance(a, ast.Constant) for a in node.args)
            ):
                arg = call.value
            elif (
                isinstance(call, ast.Name) and call.id in {"abs", "sorted"} and len(node.args) == 1
            ):
                arg = node.args[0]
            if isinstance(arg, ast.Name) and arg.id in stable and node.lineno == node.end_lineno:
                a, b = _span(text, node)
                yield Rule("normalize", arg.id, text[a:b], node.lineno, a, b)
        if isinstance(node, ast.Compare) and len(node.ops) == 1:
            rhs = node.comparators[0]
            if not (
                isinstance(rhs, ast.Name)
                and rhs.id in stable
                or isinstance(rhs, ast.Constant)
                and type(rhs.value) is int
            ):
                continue
            _, a = _span(text, node.left)
            b, _ = _span(text, rhs)
            if match := re.fullmatch(r"[ \t]*([<>]=?)[ \t]*", text[a:b]):
                key = rhs.id if isinstance(rhs, ast.Name) else str(rhs.value)
                yield Rule(
                    "bound", key, match[1], node.lineno, a + match.start(1), a + match.end(1)
                )


def _bodies(text, module):
    if len(module.body) > 128:
        return
    # Use Python line boundaries even when a literal contains a form feed.
    lines = re.split(r"(?<=\n)|(?<=\r)(?!\n)", text)
    names = Counter(n.name for n in module.body if isinstance(n, ast.FunctionDef))
    for fn in module.body:
        if not isinstance(fn, ast.FunctionDef) or fn.decorator_list or names[fn.name] != 1:
            continue
        body = fn.body[1:] if ast.get_docstring(fn) is not None else fn.body
        if not body or body[0].lineno <= fn.lineno or fn.end_lineno - fn.lineno > 128:
            continue
        start = body[0].lineno - 1
        indent = lines[start][: body[0].col_offset]
        if not re.fullmatch(r"[ \t]{1,16}", indent):
            continue
        head, tail = "".join(lines[:start]), "".join(lines[fn.end_lineno :])
        yield (fn.name, head, tail, indent), body[0].lineno, fn, body


def _source(space, mask, rule):
    # Locate added bytes in the donor's coordinates. Never credit unchanged
    # context, a deleted span, or a different file just for being nearby.
    origins = shift = 0
    for bit in sorted(bits(mask), key=lambda b: space.items[b].key()):
        e = space.items[bit]
        left = e.start + shift
        right = left + len(e.text or "")
        if left < rule.end and rule.start < right and right > left:
            origins |= bit
        shift += right - left - (e.end - e.start)
    return origins


def _variants(key, host, donor):
    _, head, _, indent = key
    source = host.source
    known = {(r.kind, r.key, r.text) for r in host.rules}
    newline = "\r\n" if head.endswith("\r\n") else "\n"
    for r in donor.rules:
        if (r.kind, r.key, r.text) in known or len(r.text) > 512:
            continue
        if r.kind == "bound":
            for old in host.rules:
                if old.kind == "bound" and old.key == r.key and old.text[0] == r.text[0]:
                    yield r, old.line, source[: old.start] + r.text + source[old.end :]
        else:
            prefix = r.text if r.kind == "guard" else f"{r.key} = {r.text}"
            yield r, host.line, head + indent + prefix + newline + source[len(head) :]


def alternatives(space, snapshots):
    """Keep the complete host and exactly one changed term from a peer."""
    if not 2 <= len(snapshots) <= 64:
        return
    groups = defaultdict(list)
    bases = {}
    used = set()
    for mask, tree in zip(space.originals, snapshots, strict=True):
        paths = {space.items[b].path for b in bits(mask)}
        if len(paths) != 1:
            continue
        (path,) = paths
        source = tree[path]
        if not source or not path.endswith(".py") or len(source) > MAX_FILE:
            continue
        module = _parse(source)
        if not module:
            continue
        old = space.base[path]
        if old is not None and path not in bases:
            original = _parse(old) if len(old) <= MAX_FILE else None
            bases[path] = {key for key, *_ in _bodies(old, original)} if original else set()
        used.add((path, source))
        for key, line, fn, body in _bodies(source, module):
            if (old is None and len(module.body) != 1) or (
                old is not None and key not in bases[path]
            ):
                continue
            rules = list(itertools.islice(_rules(source, fn, body), 16))
            groups[path, key].append(Body(source, mask, line, rules))

    def for_host(path, key, host, peers):
        old = space.base[path]
        mask = host.mask
        for donor in peers:
            if donor.mask == mask:
                continue
            for r, to, text in _variants(key, host, donor):
                if text == old or (path, text) in used:
                    continue
                origins = _source(space, donor.mask, r)
                if not origins & ~mask or not mask & ~origins or not _parse(text):
                    continue
                used.add((path, text))
                yield (
                    Edit(path, 0, len(old or ""), text, True),
                    {
                        "kind": r.kind,
                        "function": key[0],
                        "anchor": mask,
                        "provider": donor.mask,
                        "origins": origins,
                        "from": r.line,
                        "to": to,
                    },
                )

    # Round robin prevents a long first implementation from taking all slots.
    streams = [
        for_host(path, key, host, peers)
        for (path, key), peers in groups.items()
        if len(peers) > 1
        for host in peers
    ]
    for batch in itertools.zip_longest(*streams):
        yield from filter(None, batch)


def proposals(space, rows, target):
    def ranked():
        for bit, site in space.compositions.items():
            a, b = rows.get(site["anchor"]), rows.get(site["provider"])
            if not a or not b or not space.valid(bit):
                continue
            guard = site["kind"] == "guard"
            if guard and not (a & ~b and b & ~a):
                continue
            rank = (
                -int(guard and a | b == target),
                -a.bit_count(),
                site["kind"] == "normalize",
                -(a | b).bit_count(),
                -b.bit_count(),
                len(space.items[bit].text),
                bit,
            )
            yield rank, bit, {"arm": "compose", "edit": bit, "joint": a | b}

    for _, bit, why in sorted(ranked()):
        yield bit, why
