"""Try an observed expression at another edited assignment with the same target."""

from __future__ import annotations

import ast
import difflib
import itertools
import re
import warnings
from collections import defaultdict
from dataclasses import dataclass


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


def sites(old, current):
    """Group edited, single-line assignments by enclosing class and target syntax."""
    if not old or not current or old == current:
        return
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            module = ast.parse(current)
    except (SyntaxError, ValueError, RecursionError):
        return
    raw = current.encode()
    lines = [0, *(m.end() for m in re.finditer(rb"\r\n?|\n", raw))]
    changed = set()
    before = re.split(r"\r\n?|\n", old)
    after = re.split(r"\r\n?|\n", current)
    for tag, _, _, start, end in difflib.SequenceMatcher(
        None, before, after, autojunk=False
    ).get_opcodes():
        if tag != "equal":
            changed.update(range(start + 1, end + 1))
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
        for source, dest in itertools.permutations(values, 2):
            if source.line != dest.line and source.expression != dest.expression:
                yield source, dest


def proposals(base, tree, *, profile=None, passed=0, gain=0, uncovered=0):
    ranked = []
    for path in sorted(tree):
        if not path.endswith(".py"):
            continue
        hits = profile.get(path, {}) if profile is not None else {}
        for source, dest in sites(base[path], tree[path]):
            good, bad = 0, 0
            if profile is not None:
                left = hits.get(str(source.line), 0)
                right = hits.get(str(dest.line), 0)
                good, bad = left & gain, right & uncovered
                if not good or not bad or left & ~passed or right & passed:
                    continue
            order = (
                -(good | bad).bit_count(),
                abs(source.line - dest.line),
                path,
                source.start,
                dest.start,
            )
            why = {
                "path": path,
                "source": source.line,
                "destination": dest.line,
                "support": good,
                "missing": bad,
            }
            ranked.append((order, source, dest, why))
    for order, source, dest, why in sorted(ranked, key=lambda item: item[0]):
        path = why["path"]
        raw = tree[path].encode()
        changed = raw[: dest.start] + source.expression + raw[dest.stop :]
        yield {**tree, path: changed.decode()}, why
