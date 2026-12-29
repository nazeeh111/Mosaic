"""Deterministic repairs using providers, project call conventions and property definitions."""

from __future__ import annotations

import ast
from builtins import __dict__ as builtins
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import PurePosixPath

from mosaic.propagation import _parse, _span


@dataclass(frozen=True)
class Wrap:
    function: str
    start: int
    end: int


def wrappers(original, text):
    """Recognize exactly one extra unary call with a missing top-level binding."""
    if len(text) <= len(original):
        return
    module = _parse(text)
    if not module:
        return
    bound = set(builtins)
    for n in ast.walk(module):
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
            bound.add(n.id)
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            bound.add(n.name)
        if isinstance(n, ast.alias):
            bound.add(n.asname or n.name.partition(".")[0])
        if isinstance(n, ast.arg):
            bound.add(n.arg)
    for node in ast.walk(module):
        if not (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id not in bound
            and len(node.args) == 1
            and not node.keywords
            and isinstance(node.args[0], (ast.Attribute, ast.Name))
        ):
            continue
        start, end = _span(text, node)
        a, b = _span(text, node.args[0])
        if text[:start] + text[a:b] + text[end:] == original:
            yield Wrap(node.func.id, start, end)


def context(checkout):
    """Extract binding and literal keyword evidence without importing project code."""
    definitions = defaultdict(list)
    patterns = defaultdict(Counter)
    for path in sorted(checkout):
        if not path.startswith("src/") or not path.endswith(".py"):
            continue
        module = _parse(checkout[path].decode())
        if not module:
            continue
        parts = PurePosixPath(path[4:-3]).parts
        package = ".".join(parts[:-1] if parts[-1] == "__init__" else parts)
        for fn in module.body:
            if isinstance(fn, ast.FunctionDef):
                definitions[fn.name].append(package)
        for c in ast.walk(module):
            if not (
                isinstance(c, ast.Call)
                and isinstance(c.func, ast.Name)
                and len(c.args) == 1
                and len(c.keywords) == 1
            ):
                continue
            kw = c.keywords[0]
            if (
                kw.arg
                and isinstance(kw.value, ast.Constant)
                and type(kw.value.value) is int
                and 0 <= kw.value.value <= 10000
            ):
                patterns[c.func.id][(kw.arg, kw.value.value)] += 1
    return definitions, patterns


def providers(original, inputs):
    """Only a peer whose entire change is the matching import can supply a binding."""
    for key, text in sorted(inputs.items()):
        module = _parse(text)
        if not module:
            continue
        for n in module.body:
            if not (
                isinstance(n, ast.ImportFrom) and len(n.names) == 1 and not n.level and n.module
            ):
                continue
            start, end = _span(text, n)
            if text[:start] + text[end + 1 :] == original and text[end : end + 1] == "\n":
                yield n.names[0].asname or n.names[0].name, key, text[start:end], start


def linked(original, inputs, definitions, patterns, *, lookup=False, style=False):
    """Try the observed wrapper with the provider or a package-local definition."""
    for key, text in sorted(inputs.items()):
        for site in wrappers(original, text):
            if lookup:
                candidates = [
                    (None, f"from {name} import {site.function}", 0)
                    for name in sorted(definitions[site.function])
                ]
            else:
                candidates = [
                    (peer, statement, index)
                    for symbol, peer, statement, index in providers(original, inputs)
                    if symbol == site.function and key != peer
                ]
            choices = patterns[site.function] if style else {}
            options = sorted(choices, key=lambda k: (-choices[k], k))
            for peer, statement, index in candidates:
                if index > site.start or text[:index] != original[:index]:
                    continue
                for keyword in [*options, None]:
                    call = text[site.start : site.end]
                    if keyword:
                        k, v = keyword
                        call = call[:-1] + f", {k}={v})"
                    result = (
                        text[:index]
                        + statement
                        + "\n"
                        + text[index : site.start]
                        + call
                        + text[site.end :]
                    )
                    if _parse(result):
                        yield (
                            result,
                            {
                                "rule": "link",
                                "consumer": key,
                                "provider": peer,
                                "call": site.function,
                                "keyword": list(keyword) if keyword else None,
                                "usage": choices[keyword] if keyword else 0,
                            },
                        )


def prune(original, inputs):
    """Drop an added constructor assignment to a getter with no setter."""
    base = _parse(original)
    if not base:
        return
    for key, text in sorted(inputs.items()):
        module = _parse(text)
        if not module:
            continue
        for cls in module.body:
            if not isinstance(cls, ast.ClassDef):
                continue
            members = [f for f in cls.body if isinstance(f, ast.FunctionDef)]
            originals = [c for c in base.body if isinstance(c, ast.ClassDef) and c.name == cls.name]
            if len(originals) != 1:
                continue
            pristine = originals[0]
            properties = {
                f.name
                for f in members
                if len(f.decorator_list) == 1
                and isinstance(f.decorator_list[0], ast.Name)
                and f.decorator_list[0].id == "property"
                and sum(other.name == f.name for other in members) == 1
                and any(ast.dump(f) == ast.dump(base_fn) for base_fn in pristine.body)
            }
            if not properties:
                continue
            known = {ast.dump(n) for n in ast.walk(pristine) if isinstance(n, ast.Assign)}
            for fn in members:
                if fn.name != "__init__" or not fn.args.args:
                    continue
                for stmt in fn.body:
                    if not (
                        isinstance(stmt, ast.Assign)
                        and len(stmt.targets) == 1
                        and stmt.lineno == stmt.end_lineno
                        and ast.dump(stmt) not in known
                    ):
                        continue
                    target = stmt.targets[0]
                    if not (
                        isinstance(target, ast.Attribute)
                        and target.attr in properties
                        and isinstance(target.value, ast.Name)
                        and target.value.id == fn.args.args[0].arg
                    ):
                        continue
                    lines = text.splitlines(keepends=True)
                    line = lines[stmt.lineno - 1]
                    if line.strip() != ast.get_source_segment(text, stmt):
                        continue
                    del lines[stmt.lineno - 1]
                    result = "".join(lines)
                    if _parse(result):
                        yield (
                            result,
                            {
                                "rule": "getter",
                                "consumer": key,
                                "class": cls.name,
                                "field": target.attr,
                                "line": stmt.lineno,
                            },
                        )


def propose(base, inputs, files, method):
    (path,) = base
    original = base[path]
    versions = {k: t[path] for k, t in inputs.items()}
    needs = method != "peer" and any(any(wrappers(original, t)) for t in versions.values())
    definitions, patterns = context(files) if needs else ({}, {})
    for text, info in linked(
        original,
        versions,
        definitions,
        patterns,
        lookup=method.startswith("local"),
        style=method.endswith("style"),
    ):
        yield {path: text}, info
    for text, info in prune(original, versions):
        yield {path: text}, info
