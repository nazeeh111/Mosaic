"""Local repair of a patch that fixed one behavior and broke another."""

from __future__ import annotations

import ast
import difflib
import warnings
from dataclasses import dataclass

from .splices import MAX_SOURCE, _lines, _syntax, locate
from .workspace import digest


@dataclass(frozen=True)
class Choice:
    # Host 0 keeps the base except for the transplant. Host 1 does the reverse.
    site: int
    host: int
    guard: str | None = None

    def render(self, versions, sites):
        return sites[self.site].render(versions, self.host, self.guard)

    def description(self, sites):
        return {
            "site": self.site,
            "host": self.host,
            "guard": self.guard,
            **sites[self.site].label(),
        }


def _overlaps(a, b):
    """Remove repeated, previously unique lines on either side of an edit."""
    left = a.splitlines(keepends=True)
    right = b.splitlines(keepends=True)
    delta = difflib.SequenceMatcher(None, left, right, autojunk=True)
    drop = []
    for op, i, j, k, end in delta.get_opcodes():
        if op not in ("replace", "insert"):
            continue
        take = min(64, end - k)
        for side in (0, 1):
            for n in range(take, 1, -1):
                lo, hi = (k, k + n) if not side else (end - n, end)
                old = left[max(0, i - n) : i] if not side else left[j : j + n]
                if old != right[lo:hi]:
                    continue
                if (not side and right[max(0, lo - n) : lo] != old) or (
                    side and right[hi : hi + n] != old
                ):
                    continue
                raw = "".join(old)
                if (
                    a.count(raw) == 1
                    and b.count(raw) == 2
                    and sum(bool(s.strip()) for s in old) > 1
                ):
                    drop.append((lo, hi))
                    take -= n
                    break
    if drop:
        for i, j in reversed(drop):
            del right[i:j]
        return "".join(right), drop
    return None


def _alternatives(a, b):
    """Drop an added fallback clause whose body came entirely from the patch."""
    left, right = a.splitlines(), b.splitlines()
    delta = difflib.SequenceMatcher(None, left, right, autojunk=True)
    changed = [(k, end) for op, _, _, k, end in delta.get_opcodes() if op != "equal"]
    offsets = _lines(b)
    for node in ast.walk(_syntax(b)):
        if not isinstance(node, ast.If) or not node.orelse:
            continue
        start = node.body[-1].end_lineno
        end = node.end_lineno
        if not any(i <= start and end <= j for i, j in changed):
            continue
        if not right[start].lstrip().startswith(("elif ", "else:")):
            continue
        yield b[: offsets[start]] + b[offsets[end] :], start + 1


def independent(versions):
    """Two local operations that do not require executing a profile."""
    left, right = versions
    for path, a in sorted(left.items()):
        b = right[path]
        if not path.endswith(".py") or not a or not b or a == b or max(len(a), len(b)) > MAX_SOURCE:
            continue
        if result := _overlaps(a, b):
            code, spans = result
            yield (
                {**right, path: code},
                {"path": path, "kind": "overlap", "ranges": [list(p) for p in spans]},
            )
        try:
            for code, line in _alternatives(a, b):
                yield {**right, path: code}, {"path": path, "kind": "fallback", "line": line}
        except (SyntaxError, ValueError, OverflowError, RecursionError):
            continue


def static(sites):
    """Try the smallest intact transplant in each direction before larger ones."""
    for i in sorted(range(len(sites)), key=lambda i: (sites[i].size(), i)):
        for host in (1, 0):
            yield Choice(i, host)


class Programs:
    """Discard reparses of an already proposed AST, including the two endpoints."""

    def __init__(self, versions):
        self.versions = versions
        self.paths = sorted(p for p in versions[0] if versions[0][p] != versions[1].get(p))
        self.keys = {}
        self.seen = {self.identity(t) for t in versions}
        self.skipped = []
        self.duplicates = 0

    def identity(self, tree):
        parts = []
        for path in self.paths:
            text = tree[path]
            if not text or not path.endswith(".py") or len(text) > MAX_SOURCE:
                parts.append(digest(text))
                continue
            if text not in self.keys:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore", SyntaxWarning)
                    code = compile(
                        text.encode(), path, "exec", ast.PyCF_ONLY_AST, dont_inherit=True
                    )
                    compile(code, path, "exec", dont_inherit=True)
                    self.keys[text] = digest(ast.dump(code))
            parts.append(self.keys[text])
        return tuple(parts)

    def fresh(self, tree):
        try:
            key = self.identity(tree)
        except (SyntaxError, ValueError, RecursionError, OverflowError):
            self.skipped.append(digest(tree))
            return False
        if key in self.seen:
            self.duplicates += 1
            return False
        self.seen.add(key)
        return True


def propose(versions, sites, choices, programs):
    for tree, why in independent(versions):
        if programs.fresh(tree):
            yield tree, why
    for choice in choices:
        if len(programs.skipped) >= 64:
            return
        try:
            tree = choice.render(versions, sites)
        except (SyntaxError, ValueError, RecursionError, OverflowError):
            continue
        if programs.fresh(tree):
            yield tree, choice.description(sites)


def plan(base, donor):
    versions = (base, donor)
    return versions, locate(*versions), Programs(versions)
