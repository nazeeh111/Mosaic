"""Try an observed expression at another edited assignment with the same target."""

from __future__ import annotations

import ast
import itertools
import re
import warnings
from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Site:
    line: int
    start: int
    stop: int
    expression: bytes


def simple(node):
    while isinstance(node, ast.Attribute):
        node = node.value
    return isinstance(node, ast.Name) or (
        isinstance(node, ast.Constant) and (node.value is None or type(node.value) is bool)
    )


def sites(current, changed):
    """Group edited, single-line assignments by enclosing class and target syntax."""
    if not current or not changed:
        return
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            module = ast.parse(current)
    except (SyntaxError, ValueError, RecursionError):
        return
    raw = current.encode()
    lines = [0, *(m.end() for m in re.finditer(rb"\r\n?|\n", raw))]
    parents = {child: node for node in ast.walk(module) for child in ast.iter_child_nodes(node)}
    writes = defaultdict(list)
    for stmt, enclosing in parents.items():
        if not (
            isinstance(stmt, ast.Assign)
            and stmt.lineno in changed
            and stmt.lineno == stmt.end_lineno
            and len(stmt.targets) == 1
            and simple(stmt.targets[0])
            and simple(stmt.value)
        ):
            continue
        owner = enclosing
        while owner in parents and not isinstance(owner, ast.ClassDef):
            owner = parents[owner]
        pos = lines[stmt.lineno - 1]
        start, stop = pos + stmt.value.col_offset, pos + stmt.value.end_col_offset
        writes[owner, ast.dump(stmt.targets[0])].append(
            Site(stmt.lineno, start, stop, raw[start:stop])
        )
    for values in writes.values():
        for source, dest in itertools.permutations(values[:32], 2):
            if source.line != dest.line and source.expression != dest.expression:
                yield source, dest


def _locations(text, changes):
    """Locate the bytes supplied by each original edit, in the new version."""
    shift = 0
    starts = [0, *(m.end() for m in re.finditer(r"\r\n?|\n", text))]

    cursor = offset = 0
    spans = []
    lines = set()
    for edit in sorted(changes, key=lambda x: x.key()):
        start = edit.start + shift
        extra = edit.text or ""
        shift += len(extra) - (edit.end - edit.start)
        if edit.file or not extra or len(extra) > 8192:
            continue
        lo = bisect_right(starts, start)
        hi = bisect_right(starts, start + len(extra) - 1)
        lines.update(range(lo, hi + 1))
        offset += len(text[cursor:start].encode())
        cursor = start
        spans.append((edit, offset, offset + len(extra.encode())))
    return spans, lines


def variants(snapshots, sources, existing):
    """Keep local replacements whose source and destination have exact edit origins."""
    ranked = {}
    for index, (tree, changes) in enumerate(zip(snapshots, sources, strict=True)):
        paths = defaultdict(list)
        for e in changes:
            if e.path.endswith(".py") and tree[e.path]:
                paths[e.path].append(e)
        for path, items in sorted(paths.items()):
            text = tree[path]
            spans, lines = _locations(text, items)
            if len(lines) < 2:
                continue
            for src, dst in sites(text, lines):
                origin = next((e for e, i, j in spans if i <= src.start and src.stop <= j), None)
                if origin is None:
                    continue
                for host, i, j in spans:
                    if i <= dst.start and dst.stop <= j:
                        raw = host.text.encode()
                        new = raw[: dst.start - i] + src.expression + raw[dst.stop - i :]
                        edit = replace(host, text=new.decode())
                        rank = (abs(src.line - dst.line), path, src.start, dst.start, index)
                        if edit not in existing and (edit not in ranked or rank < ranked[edit][0]):
                            ranked[edit] = (rank, host, origin, index, src.line, dst.line)
                        break
    return {e: ranked[e][1:] for e in sorted(ranked, key=lambda e: ranked[e][0])[:64]}


def propose(space, rows, incomplete, target, observe):
    """Let a newly successful check suggest a value for an uncovered behavior."""
    parents = [m for m in space.originals if m in rows and m not in incomplete]
    if not parents or not space.assignments:
        return
    parent = max(parents, key=lambda m: (rows[m].bit_count(), (rows[m] & ~rows[0]).bit_count()))
    gain = rows[parent] & ~rows[0]
    missing = target
    for m in (0, *parents):
        missing &= ~rows[m]
    if not gain or not missing:
        return
    ranked = []
    profile = None
    for bit, (host, _, owner, src, dst) in space.assignments.items():
        if owner != parent:
            continue
        mask = (parent ^ host) | bit
        if mask in rows or not space.valid(mask):
            continue
        if profile is None:
            profile = observe(parent)
            if profile is None:
                return
        path = space.items[host].path
        hits = profile.get(path, {})
        a, b = hits.get(str(src), 0), hits.get(str(dst), 0)
        good, bad = a & gain, b & missing
        if not good or not bad or a & ~rows[parent] or b & rows[parent]:
            continue
        rank = (-(good | bad).bit_count(), abs(src - dst), path, src, dst, bit)
        why = {
            "arm": "assignment",
            "parent": parent,
            "edit": bit,
            "source": src,
            "destination": dst,
            "path": path,
            "support": good,
            "missing": bad,
        }
        ranked.append((rank, mask, why))
    for _, mask, why in sorted(ranked):
        if space.parses(mask):
            yield mask, why
