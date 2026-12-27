"""Replace a conditional between local assignments with one of its two bodies."""

from __future__ import annotations

import ast
import itertools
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
        original = ast.parse(text)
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
        except (ValueError, SyntaxError, RecursionError):
            return None
        if changed != 1 or ast.dump(original) != ast.dump(observed):
            return None
        return {**base, self.path: candidate}


def choices(space):
    result = []
    for path, text in sorted(space.base.items()):
        if not path.endswith(".py") or not text:
            continue
        lines = text.splitlines(keepends=True)
        offsets = list(itertools.accumulate(map(len, lines), initial=0))
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            try:
                root = ast.parse(text)
            except (ValueError, SyntaxError, RecursionError):
                continue
        for node in ast.walk(root):
            if not isinstance(node, ast.If) or not node.orelse:
                continue
            if not outputs(node.body) & outputs(node.orelse):
                continue
            start, stop = offsets[node.lineno - 1], offsets[node.end_lineno]
            touching = 0
            for bit, e in space.items.items():
                if e.path == path and (e.start < stop and (e.end > start or e.start == start)):
                    touching |= bit
            support = [i for i, m in enumerate(space.originals) if m & touching]
            for label, block in (("then", node.body), ("else", node.orelse)):
                replacement = lift(lines, node, block)
                if not replacement:
                    continue
                uses = sum(isinstance(n, ast.Subscript) for child in block for n in ast.walk(child))
                result.append(Choice(path, start, stop, node, label, replacement, uses, support))
    return result
