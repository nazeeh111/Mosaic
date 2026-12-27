"""Propose a local choice between two function bodies using observed call contexts.

Only the Python test driver uses tracing. The generated source has no runtime
dependency on the profiler, test IDs or the harness. No argument values leave
the profiler. A high separation score cannot replace executing a proposal.
"""

from __future__ import annotations

import ast
import difflib
import inspect
import sys
import textwrap
from collections import defaultdict
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Region:
    path: str
    function: str
    # One-based [first, stop) statement spans. An empty span is an insertion.
    left: tuple[int, int]
    right: tuple[int, int]
    attributes: tuple[tuple[str, str], ...]
    types: tuple[str, ...]


def _definitions(source):
    result = {}
    tree = ast.parse(source)
    types = tuple(n.name for n in tree.body if isinstance(n, ast.ClassDef))
    for group, prefix in [
        (tree.body, ""),
        *((n.body, n.name + ".") for n in tree.body if isinstance(n, ast.ClassDef)),
    ]:
        for node in group:
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            if any(isinstance(n, (ast.Yield, ast.YieldFrom)) for n in ast.walk(node)):
                continue
            name = prefix + node.name
            result[name] = node if name not in result else None
    return result, types


def _span(fn, i, j):
    start = fn.body[i].lineno if i < len(fn.body) else fn.end_lineno + 1
    return (start, fn.body[j - 1].end_lineno + 1 if j > i else start)


def regions(left, right):
    """Match whole statements, with identical signatures and lexical owners."""
    result = []
    for path in sorted(left):
        if (
            not path.endswith(".py")
            or not left[path]
            or not right.get(path)
            or left[path] == right[path]
        ):
            continue
        old, old_types = _definitions(left[path])
        new, new_types = _definitions(right[path])
        for name in sorted(old.keys() & new.keys()):
            a, b = old[name], new[name]
            if not a or not b or type(a) != type(b) or ast.dump(a.args) != ast.dump(b.args):
                continue
            attrs = tuple(
                sorted(
                    {
                        (n.value.id, n.attr)
                        for f in (a, b)
                        for n in ast.walk(f)
                        if isinstance(n, ast.Attribute)
                        and isinstance(n.value, ast.Name)
                        and not n.attr.startswith("__")
                    }
                )
            )
            types = tuple(sorted(set(old_types) & set(new_types)))
            diff = difflib.SequenceMatcher(
                None, [ast.dump(n) for n in a.body], [ast.dump(n) for n in b.body], autojunk=False
            )
            edits = [(i, j, k, l) for op, i, j, k, l in diff.get_opcodes() if op != "equal"]
            if len(edits) > 1:
                edits.append((edits[0][0], edits[-1][1], edits[0][2], edits[-1][3]))
            for i, j, k, l in edits:
                if a.body[0].lineno == a.lineno or b.body[0].lineno == b.lineno:
                    continue
                spans = _span(a, i, j), _span(b, k, l)
                result.append(Region(path, name, *spans, attrs, types))
    return result


def _facts(region, frame):
    # No repr(), descriptors, user-defined equality or truthiness.
    variables = {
        k: v for k, v in frame.f_locals.items() if k.isidentifier() and not k.startswith("__")
    }
    for obj, name in region.attributes:
        if obj in variables:
            try:
                field = inspect.getattr_static(variables[obj], name)
            except (TypeError, AttributeError):
                continue
            if not inspect.isdatadescriptor(field) and not inspect.ismethoddescriptor(field):
                variables[obj + "." + name] = field
    scalar = (type(None), bool, int, float, str, bytes, list, tuple, dict, set, frozenset)
    for name, value in variables.items():
        actual = type(value)
        yield name + " is None", value is None
        if any(actual is t for t in scalar):
            yield f"not {name}", not value
            for t in scalar[1:]:
                yield f"type({name}) is {t.__name__}", actual is t
            if actual is bool:
                yield f"{name} is True", value
            if actual is int:
                yield f"{name} < 0", value < 0
                yield f"{name} == 1", value == 1
            if actual is not type(None) and any(actual is t for t in scalar[4:]):
                yield f"len({name}) == 1", len(value) == 1
        for target in region.types[:64]:
            cls = frame.f_globals.get(target)
            if isinstance(cls, type):
                yield f"type({name}) is {target}", actual is cls


class Profile:
    """Collect predicate occupancy per site and test. Bound repeated traffic."""

    def __init__(self, root, sites, side):
        self.lookup = defaultdict(dict)
        self.data = defaultdict(lambda: defaultdict(dict))
        self.limit = 128
        for i, region in enumerate(sites):
            start, _ = getattr(region, side)
            key = (str(Path(root, region.path).resolve()), region.function)
            self.lookup[key].setdefault(start, []).append((i, region))

    @contextmanager
    def test(self, name):
        hits = defaultdict(int)

        def dispatch(frame, event, arg):
            code = frame.f_code
            locations = self.lookup.get((code.co_filename, code.co_qualname))
            if not locations:
                return None

            def record(local, kind, value):
                if kind == "line":
                    for i, site in locations.get(local.f_lineno, ()):
                        if hits[i] >= self.limit:
                            continue
                        hits[i] += 1
                        entry = self.data[str(i)][name]
                        for fact, result in _facts(site, local):
                            entry[fact] = entry.get(fact, 0) | (2 if result else 1)
                return record

            return record

        previous = sys.gettrace()
        sys.settrace(dispatch)
        try:
            yield
        finally:
            sys.settrace(previous)


def _plan(a, b):
    """A test can visit a region several times. Keep mixed observations distinct."""
    if not a or not b:
        return
    combined = [*a, *b]
    for feature in sorted(set.intersection(*(set(t) for t in combined))):
        for invert in (False, True):
            expected = 1 if invert else 2
            route = [(t[feature], 3 - expected) for t in a] + [(t[feature], expected) for t in b]
            if any(not observed & wanted for observed, wanted in route):
                continue
            exact = sum(observed == wanted for observed, wanted in route)
            if not exact:
                continue
            condition = feature
            if invert:
                if condition.startswith("not "):
                    condition = condition[4:]
                elif " is " in condition:
                    condition = condition.replace(" is ", " is not ", 1)
                else:
                    condition = f"not ({feature})"
            yield condition, exact, len(combined) - exact


def combine(left, right, region, condition):
    """Route between whole statements, retaining the rest of the right version."""
    x, y = region.left
    p, q = region.right
    path = region.path
    old = left[path].splitlines(keepends=True)
    new = right[path].splitlines(keepends=True)
    a, b = "".join(old[x - 1 : y - 1]), "".join(new[p - 1 : q - 1])
    if not a and not b:
        return None
    pad = (b or a).splitlines()[0]
    pad = pad[: len(pad) - len(pad.lstrip())]
    if not pad:
        return None
    if not b:
        condition = f"not ({condition})"
        a, b = "", a
    body = f"{pad}if {condition}:\n" + textwrap.indent(b.rstrip("\n") + "\n", "    ")
    if a:
        body += f"{pad}else:\n" + textwrap.indent(a.rstrip("\n") + "\n", "    ")
    code = "".join(new[: p - 1]) + body + "".join(new[q - 1 :])
    try:
        compile(code, path, "exec")
    except (SyntaxError, ValueError):
        return None
    return {**right, path: code}


def proposals(left, right, sites, left_profile, right_profile, prefer_left, prefer_right):
    ranks = []
    for i, site in enumerate(sites):
        a = [values for name, values in left_profile.get(str(i), {}).items() if name in prefer_left]
        b = [
            values for name, values in right_profile.get(str(i), {}).items() if name in prefer_right
        ]
        length = (site.left[1] - site.left[0]) + (site.right[1] - site.right[0])
        for expr, exact, mixed in _plan(a, b):
            ranks.append((-exact, mixed, length, len(expr), expr, i))
    for score, mixed, length, _, expr, i in sorted(ranks):
        tree = combine(left, right, sites[i], expr)
        if tree is not None:
            yield (
                tree,
                {"region": i, "condition": expr, "exact": -score, "mixed": mixed, "lines": length},
            )
