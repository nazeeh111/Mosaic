"""Replace a conditional between local assignments with one of its two bodies."""

from __future__ import annotations

import ast
import itertools
import re
import warnings
from dataclasses import dataclass


def outputs(block):
    assigned = set()

    def visit(lines):
        for node in lines:
            if isinstance(node, ast.Assign) and all(isinstance(t, ast.Name) for t in node.targets):
                assigned.update(t.id for t in node.targets)
            elif isinstance(node, ast.If):
                if not (visit(node.body) and visit(node.orelse)):
                    return False
            else:
                return False
        return True

    return assigned if visit(block) else set()


def lift(lines, node, body):
    # Handle only suites with their own indentation, keeping physical line endings.
    header = lines[node.lineno - 1]
    indent = header[: len(header) - len(header.lstrip(" \t"))]
    if not header[len(indent) :].startswith(("if ", "if(", "if\t")):
        return None
    top = body[0].lineno - 1
    first = lines[top]
    prefix = first[: len(first) - len(first.lstrip(" \t"))]
    if not (prefix.startswith(indent) and len(prefix) > len(indent)):
        return None
    while top > node.lineno and lines[top - 1].startswith(prefix + "#"):
        top -= 1
    result = []
    for line in lines[top : body[-1].end_lineno]:
        if line.startswith(prefix):
            result.append(indent + line[len(prefix) :])
        elif not line.strip():
            result.append(line)
        else:
            return None
    return "".join(result)


@dataclass
class Choice:
    path: str
    start: int
    stop: int
    before: ast.If
    keep: str
    replacement: str
    uses: int
    support: list[int]

    def rank(self, localized):
        return (
            -len(self.support) if localized else 0,
            self.uses,
            self.keep != "else",
            self.path,
            self.start,
        )

    def apply(self, base):
        text = base[self.path]
        candidate = text[: self.start] + self.replacement + text[self.stop :]
        try:
            original = ast.parse(text)
        except (SyntaxError, ValueError, RecursionError):
            return None
        # Compare with independently deleting the node in the syntax tree. This
        # catches damaged indentation, dangling else clauses and multiline literals.
        changed = 0
        for parent in ast.walk(original):
            for field in ("body", "orelse"):
                nodes = getattr(parent, field, None)
                if not isinstance(nodes, list):
                    continue
                for i, node in enumerate(nodes):
                    if (
                        isinstance(node, ast.If)
                        and node.lineno == self.before.lineno
                        and node.col_offset == self.before.col_offset
                    ):
                        nodes[i : i + 1] = node.orelse if self.keep == "else" else node.body
                        changed += 1
                        break
        try:
            observed = ast.parse(candidate)
            same = changed == 1 and ast.dump(original) == ast.dump(observed)
        except (ValueError, SyntaxError, RecursionError):
            return None
        if not same:
            return None
        return {**base, self.path: candidate}


def _in_function(node, parents):
    """Avoid module-level changes and scopes with explicit nonlocal writes."""
    while node in parents:
        node = parents[node]
        if isinstance(node, ast.ClassDef):
            return False
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            return not any(isinstance(n, (ast.Global, ast.Nonlocal)) for n in ast.walk(node))
    return False


def choices(space, *, local=False):
    result = []
    for path, text in sorted(space.base.items()):
        if not path.endswith(".py") or not text:
            continue
        changed = [(b, e) for b, e in space.items.items() if e.path == path]
        if local and len(changed) < 2:
            continue
        offsets = [0, *(m.end() for m in re.finditer(r"\r\n?|\n", text)), len(text)]
        lines = [text[i:j] for i, j in itertools.pairwise(offsets)]
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            try:
                root = ast.parse(text)
            except (ValueError, SyntaxError, RecursionError):
                continue
        parents = {n: p for p in ast.walk(root) for n in ast.iter_child_nodes(p)} if local else {}
        for node in ast.walk(root):
            if not isinstance(node, ast.If) or not node.orelse:
                continue
            if not outputs(node.body) & outputs(node.orelse):
                continue
            start, stop = offsets[node.lineno - 1], offsets[node.end_lineno]
            touching = 0
            for bit, e in changed:
                if e.start < stop and (e.end > start or e.start == start):
                    touching |= bit
            support = [i for i, m in enumerate(space.originals) if m & touching]
            if local and (
                len({space.originals[i] for i in support}) < 2
                or stop - start > 8192
                or not _in_function(node, parents)
            ):
                continue
            for label, block in (("then", node.body), ("else", node.orelse)):
                replacement = lift(lines, node, block)
                if not replacement:
                    continue
                uses = sum(isinstance(n, ast.Subscript) for child in block for n in ast.walk(child))
                result.append(Choice(path, start, stop, node, label, replacement, uses, support))
    return result


def alternatives(space):
    """Retain only a few small, exact contractions of a collectively edited site."""
    if len(set(space.originals)) < 2:
        return
    candidates = sorted(choices(space, local=True), key=lambda c: c.rank(True))
    for item in candidates[:4]:
        if item.apply(space.base) is None:
            continue
        yield (
            item,
            {
                "path": item.path,
                "start": item.before.lineno,
                "end": item.before.end_lineno,
                "retain": item.keep,
                "support": sorted({space.originals[i] for i in item.support}),
            },
        )


def propose(space, rows, incomplete, target, observe):
    """A failing test must have visited the choice on the unmodified base."""
    seen = {m for m in space.originals if m in rows and m not in incomplete}
    missing = target & ~rows[0]
    for parent in seen:
        missing &= ~rows[parent]
    if not missing:
        return
    profile = None
    for bit, site in space.branches.items():
        voters = [m for m in site["support"] if m in seen and rows[m] & ~rows[0]]
        if len(voters) < 2 or bit in rows or not space.valid(bit):
            continue
        if profile is None:
            profile = observe(0)
            if profile is None:
                return
        hits = 0
        for line, tests in profile.get(site["path"], {}).items():
            if site["start"] <= int(line) <= site["end"]:
                hits |= tests
        if hits & missing:
            yield bit, {"arm": "simplify", "edit": bit, "voters": voters, "missing": hits & missing}
