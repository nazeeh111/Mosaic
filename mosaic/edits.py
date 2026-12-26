"""A common coordinate system for independent runs.

Masks are local to a space. Only file contents, never mask numbers, identify
a candidate across sessions. Structural compatibility is deliberately weak.
"""

from __future__ import annotations

import ast
import difflib
import itertools
import re
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass

Tree = dict[str, str | None]  # Explicit None for an absent path.


def bits(mask: int) -> Iterator[int]:
    while mask:
        low = mask & -mask
        yield low
        mask ^= low


@dataclass(frozen=True)
class Edit:
    path: str
    start: int
    end: int
    text: str | None
    file: bool = False  # Whole-file creation or removal.

    def key(self):
        return self.path, self.start, self.end, self.file, self.text is None, self.text

    def collides(self, other: Edit) -> bool:
        if self.path != other.path:
            return False
        if self.file or other.file:
            return True
        if self.start == self.end and other.start == other.end:
            return self.start == other.start
        return self.start < other.end and other.start < self.end


def _offsets(parts):
    return list(itertools.accumulate(map(len, parts), initial=0))


def _changes(a, b):
    # Repeated lines are important for small functions. On large files the
    # popularity heuristic bounds quadratic matching on boilerplate.
    matcher = difflib.SequenceMatcher(None, a, b, autojunk=max(len(a), len(b)) > 1200)
    for op, i, j, k, l in matcher.get_opcodes():
        if op != "equal":
            yield i, j, k, l


def edits(path: str, old: str | None, new: str | None) -> Iterator[Edit]:
    if old == new:
        return
    if old is None or new is None:
        yield Edit(path, 0, len(old or ""), new, True)
        return
    a, b = old.splitlines(True), new.splitlines(True)
    offsets = _offsets(a)
    for i, j, k, l in _changes(a, b):
        if j - i == l - k and j - i <= 16:
            # Preserve independent changes on a single line. Never split a
            # token or invent text. A run of inserted lines stays intact.
            for p, q in zip(range(i, j), range(k, l)):
                if len(a[p]) + len(b[q]) > 4096:
                    yield Edit(path, offsets[p], offsets[p + 1], b[q])
                    continue
                left, right = (re.findall(r"\w+|[ \t]+|\r\n|[^\w \t]", s) for s in (a[p], b[q]))
                pos = _offsets(left)
                for u, v, x, y in _changes(left, right):
                    yield Edit(path, offsets[p] + pos[u], offsets[p] + pos[v], "".join(right[x:y]))
        else:
            yield Edit(path, offsets[i], offsets[j], "".join(b[k:l]))


def _bindings(source):
    """Names introduced in Python. Hints cannot exclude a candidate."""
    try:
        root = ast.parse(source or "")
    except (SyntaxError, ValueError, RecursionError):
        return set()
    names = set()
    for node in ast.walk(root):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            names.add(node.id)
        elif isinstance(node, ast.alias):
            names.add(node.asname or node.name.split(".")[0])
    return names


class Space:
    def __init__(
        self, base: Tree, snapshots: list[Tree], requires: dict[str, list[str]] | None = None
    ):
        self.base = base
        sources = []
        for tree in snapshots:
            if tree.keys() != base.keys():
                raise ValueError("snapshot paths differ from task")
            sources.append({e for p in base for e in edits(p, base[p], tree[p])})
        unique = sorted(set().union(*sources), key=Edit.key)
        if len(unique) > 1024:
            raise ValueError("over 1024 edits, scope the task to fewer source paths or snapshots")
        self.items = {1 << i: e for i, e in enumerate(unique)}
        self.full = (1 << len(unique)) - 1
        index = {e: b for b, e in self.items.items()}
        self.originals = [sum(index[e] for e in src) for src in sources]
        self.conflicts = {b: 0 for b in self.items}
        self.paths = defaultdict(int)
        for bit, edit in self.items.items():
            self.paths[edit.path] |= bit
        for p in self.paths.values():
            for b, c in itertools.combinations(bits(p), 2):
                if self.items[b].collides(self.items[c]):
                    self.conflicts[b] |= c
                    self.conflicts[c] |= b
        self.needs = [
            (self.paths[p], self.paths[q]) for p, qs in (requires or {}).items() for q in qs
        ]
        self.hints = self._dependencies(snapshots)
        for mask, tree in zip(self.originals, snapshots):
            if self.render(mask) != tree:
                raise ValueError("edit decomposition did not round trip")

    def _dependencies(self, snapshots):
        providers = defaultdict(int)
        for path, old in self.base.items():
            if not path.endswith(".py"):
                continue
            known = _bindings(old)
            for snap, mask in zip(snapshots, self.originals):
                if old == snap[path]:
                    continue
                added = _bindings(snap[path]) - known
                for bit in bits(mask & self.paths[path]):
                    for name in added.intersection(re.findall(r"\w+", self.items[bit].text or "")):
                        text = self.items[bit].text or ""
                        if re.search(
                            r"\b(?:def|class|import|as)\s+"
                            + re.escape(name)
                            + r"\b|\b"
                            + re.escape(name)
                            + r"\s*=(?!=)",
                            text,
                        ):
                            providers[name] |= bit
        hints = {}
        for b, e in self.items.items():
            deps = 0
            for name in re.findall(r"\w+", e.text or ""):
                target = providers.get(name, 0)
                if target.bit_count() == 1 and target != b:
                    deps |= target
            if deps:
                hints[b] = deps
        return hints

    def valid(self, mask: int) -> bool:
        return (
            not mask & ~self.full
            and not any(self.conflicts[b] & mask for b in bits(mask))
            and all(not (mask & p) or mask & q for p, q in self.needs)
        )

    def close(self, mask: int) -> int:
        """One dependency-guided proposal. Keep the unclosed option too."""
        pending = mask
        while pending:
            more = 0
            for b in bits(pending):
                more |= self.hints.get(b, 0)
            for p, q in self.needs:
                if mask & p and not mask & q:
                    more |= q
            pending = more & ~mask
            mask |= pending
        return mask

    def overlay(self, left: int, right: int) -> int:
        for b in bits(right):
            left &= ~self.conflicts[b]
        return left | right

    def render(self, mask: int) -> Tree:
        if mask & ~self.full or any(self.conflicts[b] & mask for b in bits(mask)):
            raise ValueError("conflicting edits")
        result = self.base.copy()
        for path, selected in self.paths.items():
            if not (mask & selected):
                continue
            old = self.base[path] or ""
            pos, pieces = 0, []
            for bit in bits(selected & mask):
                edit = self.items[bit]
                if edit.file:
                    result[path] = edit.text
                    break
                pieces.extend([old[pos : edit.start], edit.text])
                pos = edit.end
            else:
                result[path] = "".join(pieces) + old[pos:]
        return result

    def enumerate(self, limit: int):
        """Enumerate conflict-free subsets, stopping at the first omitted mask."""
        stack = [(0, self.full)]
        count = 0
        visits = 0
        while stack:
            mask, rest = stack.pop()
            visits += 1
            if visits > 64 * limit + 4096:
                return False
            if any(mask & p and not (mask | rest) & q for p, q in self.needs):
                continue
            if not rest:
                if count >= limit:
                    return False
                yield mask
                count += 1
                continue
            b = rest & -rest
            stack.append((mask | b, (rest ^ b) & ~self.conflicts[b]))
            stack.append((mask, rest ^ b))
        return True

    def universe(self, limit=4096):
        it = self.enumerate(limit)
        found = []
        try:
            while True:
                found.append(next(it))
        except StopIteration as end:
            return found, end.value
