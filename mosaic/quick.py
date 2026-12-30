"""Try edits from a long history before paying to run each submitted program."""

from __future__ import annotations

import ast
import re
import warnings
from collections import Counter

from .edits import bits
from .separation import hypotheses


def regions(space, path, group):
    """Split an existing Python file only when every edit lies inside one function."""
    text = space.base[path]
    if not text or not path.endswith(".py") or len(text) > 131072 or group.bit_count() < 2:
        return [group]
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            module = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError, OverflowError):
        return [group]
    lines = [0, *(m.end() for m in re.finditer(r"\r\n?|\n", text)), len(text)]
    # Top-level functions and ordinary methods are disjoint. Nested
    # functions remain with the enclosing one.
    functions = []
    for stmt in module.body:
        for node in stmt.body if isinstance(stmt, ast.ClassDef) else [stmt]:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                functions.append((lines[node.lineno - 1], lines[node.end_lineno]))
    if not 2 <= len(functions) <= 256:
        return [group]
    parts = {}
    for b in bits(group):
        e = space.items[b]
        if e.file:
            return [group]
        for start, end in functions:
            if start <= e.start < end and e.end <= end:
                parts[start] = parts.get(start, 0) | b
                break
        else:
            return [group]
    return list(parts.values())


def order(space, group, votes):
    """Interleave each next edit with its compatible pairs with earlier edits."""
    ranked = sorted(bits(group), key=lambda b: (-votes[b], b))
    for i, b in enumerate(ranked[:32]):
        yield b
        for a in ranked[:i]:
            if not space.conflicts[a] & b:
                yield a | b


def schedule(space):
    votes = Counter(b for m in space.originals for b in bits(m))
    parts = sorted(
        g for path, group in space.paths.items() if group for g in regions(space, path, group)
    )
    return {g: tuple(order(space, g, votes)) for g in parts}


def propose(space, names, rows, unknown, seen, streams):
    groups = list(streams)
    if not groups or not rows or len(groups) * (len(names) + len(rows)) > 250_000:
        return None
    if len(groups) == 1:
        # Give complete submissions a chance on a single entangled body.
        for m in space.originals[:2]:
            if m not in seen and space.valid(m):
                return m, {"arm": "quick", "source": True}
    tables, possible, ambiguous, anchors = hypotheses(groups, names, rows, unknown, unique=True)
    choices = anchors.copy()
    questions = []
    for check in bits(ambiguous):
        domain = [g for g in groups if possible[g] & check]
        if any(g not in choices for g in domain):
            questions.append((len(domain), check, domain))
    # Reuse a positive version on half the candidates. The other half
    # can test new edits. With a unique winning version a second pass
    # rules out every file on which that version changed.
    for n, check, domain in sorted(questions):
        free = [g for g in domain if g not in choices]
        kept = sum(1 for g in domain if g in choices and tables[g][0][choices[g]] & check)
        free.sort(key=lambda g: len(tables[g][0]))
        for g in free[: max(0, (n + 1) // 2 - kept)]:
            choices[g] = min(
                (m for m, v in tables[g][0].items() if v & check), key=lambda m: (m.bit_count(), m)
            )
    for mode, fixed in (("split", choices), ("hold", anchors), ("explore", {})):
        mask = sum(fixed.values())
        for g in groups:
            if g in fixed:
                continue
            good = tables[g][0]
            part = next((m for m in streams[g] if m not in good), None)
            if part is None:
                part = min(
                    good,
                    key=lambda m, h=good, w=possible[g]: (
                        -(h[m] & w).bit_count(),
                        m.bit_count(),
                        m,
                    ),
                )
            mask |= part
        if mask not in seen and space.valid(mask):
            return mask, {
                "arm": "quick",
                "mode": mode,
                "regions": len(groups),
                "held": len(anchors),
                "split": len(fixed) - len(anchors) if mode == "split" else 0,
            }
    return None
