"""Find executable alternatives inside the same Python edit.

The left and right sources supply every replacement. A site is a pair
of byte-aligned expressions, statement ranges, or larger lexical regions.
Source outside a selected range remains byte-for-byte intact.
"""

from __future__ import annotations

import ast
import difflib
import itertools
import re
import textwrap
import warnings
from collections import Counter
from dataclasses import dataclass

FUNCTION = (ast.FunctionDef, ast.AsyncFunctionDef)
SCOPES = (*FUNCTION, ast.ClassDef)
LIMIT = 48
MAX_SOURCE = 512_000
MAX_RANGE = 12_000


def _syntax(text):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        return ast.parse(text)


def _shape(node):
    if isinstance(node, ast.AST):
        return ast.dump(node)
    if isinstance(node, list):
        return tuple(map(_shape, node))
    return node


def _lines(text):
    return [0, *(m.end() for m in re.finditer(r"\r\n?|\n", text)), len(text)]


@dataclass(frozen=True)
class Span:
    start: int
    end: int
    line: int
    pad: str = ""

    def read(self, text):
        return text[self.start : self.end]


@dataclass(frozen=True)
class Site:
    path: str
    owner: str
    kind: str
    spans: tuple[Span, Span]
    # Only rooted paths already present in the two sources can become predicates.
    paths: tuple[str, ...] = ()
    attributes: tuple[str, ...] = ()

    def label(self):
        return {
            "path": self.path,
            "owner": self.owner,
            "kind": self.kind,
            "lines": [s.line for s in self.spans],
        }

    def size(self):
        return sum(s.end - s.start for s in self.spans)

    def render(self, versions, host, condition=None):
        """Condition true selects the right side. An absent condition transplants."""
        a, b = (s.read(t[self.path]) for s, t in zip(self.spans, versions, strict=True))
        code = versions[host][self.path]
        target = self.spans[host]
        if condition is None:
            body = (b, a)[host]
            if self.kind == "expression":
                body = f"({body})"
        elif self.kind == "expression":
            # Parenthesize both arms before parsing, including lambdas and tuples.
            expr = _syntax(f"(({b}) if ({condition}) else ({a}))").body[0].value
            body = f"({ast.unparse(expr)})"
        elif self.kind == "statements":
            pad = target.pad
            if not b:
                b, a = a, ""
                condition = f"not ({condition})"
            newline = "\r\n" if "\r\n" in code else "\n"

            def block(raw):
                return textwrap.indent(raw.rstrip("\r\n") + newline, "    ")

            body = f"{pad}if {condition}:{newline}" + block(b)
            if a:
                body += f"{pad}else:{newline}" + block(a)
        else:
            raise ValueError("this site cannot be conditional")
        source = code[: target.start] + body + code[target.end :]
        return {**versions[host], self.path: source}


class Source:
    def __init__(self, code):
        self.code = code
        self.root = _syntax(code)
        self.offsets = _lines(code)
        self.tails = Counter()
        for n in ast.walk(self.root):
            if (
                isinstance(n, ast.Attribute)
                and isinstance(n.value, ast.Attribute)
                and not n.attr.startswith("_")
            ):
                self.tails[n.value.attr, n.attr] += 1

    def pos(self, line, col):
        start = self.offsets[line - 1]
        return start + len(self.code[start : self.offsets[line]].encode()[:col].decode())

    def expr(self, node, line):
        return Span(
            self.pos(node.lineno, node.col_offset),
            self.pos(node.end_lineno, node.end_col_offset),
            line,
        )

    def block(self, nodes, start, stop):
        def first(n):
            decorators = getattr(n, "decorator_list", ())
            return decorators[0].lineno if decorators else n.lineno

        # Reject one-line suites, semicolon-separated statements and inline
        # insertions whose physical range overlaps a sibling.
        if (
            start and start < len(nodes) and nodes[start - 1].end_lineno >= first(nodes[start])
        ) or (stop and stop < len(nodes) and nodes[stop - 1].end_lineno >= first(nodes[stop])):
            return None
        if start < len(nodes):
            line = first(nodes[start])
            col = nodes[start].col_offset
        elif nodes:
            line = nodes[-1].end_lineno + 1
            col = nodes[-1].col_offset
        else:
            return None
        offset = self.offsets[line - 1]
        end = self.offsets[nodes[stop - 1].end_lineno] if stop > start else offset
        pad = self.code[offset : offset + col] if start < len(nodes) else " " * col
        if pad.strip(" ") or (
            start == len(nodes) and offset and self.code[offset - 1] not in "\r\n"
        ):
            return None
        return Span(offset, end, line, pad)


def _expression(old, new):
    """Descend while a single load expression accounts for the entire difference."""
    last = None
    while True:
        if (
            isinstance(old, ast.expr)
            and isinstance(new, ast.expr)
            and all(
                not isinstance(n, (ast.Starred, ast.Slice, ast.FormattedValue))
                and isinstance(getattr(n, "ctx", ast.Load()), ast.Load)
                for n in (old, new)
            )
        ):
            last = old, new
        if type(old) is not type(new) or isinstance(
            old,
            (ast.Lambda, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp, ast.JoinedStr),
        ):
            break
        if isinstance(old, ast.AST):
            pairs = [(v, getattr(new, k)) for k, v in ast.iter_fields(old)]
        elif isinstance(old, list) and len(old) == len(new):
            pairs = list(zip(old, new, strict=True))
        else:
            break
        delta = [(a, b) for a, b in pairs if _shape(a) != _shape(b)]
        if len(delta) != 1:
            break
        old, new = delta[0]
        if isinstance(old, ast.stmt) or isinstance(new, ast.stmt):
            break
    return last


def _path(n):
    names = []
    while isinstance(n, ast.Attribute):
        if n.attr.startswith("_") or len(names) == 3:
            return None
        names.append(n.attr)
        n = n.value
    if isinstance(n, ast.Name) and not n.id.startswith("__"):
        return ".".join([n.id, *reversed(names)])
    return None


def _vocabulary(parts, functions, tails):
    """Follow directly relevant receiver pairs one more field when seen in source."""
    touched = set()
    attributes = set()
    for entry in parts:
        for n in ast.walk(entry):
            if isinstance(n, (ast.Name, ast.Attribute)) and (name := _path(n)):
                touched.add(name)
                if isinstance(n, ast.Attribute):
                    attributes.add(name)
    parameters = [
        n.arg
        for n in ast.walk(functions[0].args)
        if isinstance(n, ast.arg) and not n.arg.startswith("__")
    ]
    # A parameter can control a changed statement even if it is not read there.
    available = set(parameters)
    available.update(
        n.id
        for n in ast.walk(functions[1])
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)
    )
    direct = {v for v in touched if v.partition(".")[0] in available}
    references = {v for v in direct if "." in v}
    extended = {}
    for v in references:
        field = v.rsplit(".", 1)[1]
        if any(p != v and p.endswith("." + field) for p in references):
            extended.update({f"{v}.{t}": freq for (h, t), freq in tails.items() if h == field})
    peers = sorted(extended, key=lambda p: (-extended[p], p.rsplit(".", 1)[1], p))
    order = dict.fromkeys([*sorted(direct), *parameters, *peers])
    return tuple(itertools.islice(order, 64)), tuple(sorted(attributes & direct))


def _different_header(a, b, suites):
    return any(_shape(v) != _shape(getattr(b, k)) for k, v in ast.iter_fields(a) if k not in suites)


def _matching_scopes(left, right):
    def owners(nodes):
        matches = {}
        for n in nodes:
            if isinstance(n, SCOPES):
                key = type(n), n.name
                matches[key] = n if key not in matches else None
        return matches

    new = owners(right)
    for key, old in owners(left).items():
        if old and new.get(key):
            yield old, new[key]


def _sites(path, sources):
    left, right = sources
    tails = left.tails + right.tails

    def emit(nodes, indexes, owner, functions, kind):
        spans = [s.block(group, *r) for s, group, r in zip(sources, nodes, indexes, strict=True)]
        a, b = spans
        if not a or not b or a.pad != b.pad:
            return
        if a.read(left.code) == b.read(right.code):
            return
        if not functions or kind == "scope":
            yield Site(path, owner, "scope", (a, b))
            return
        old, new = [g[i:j] for g, (i, j) in zip(nodes, indexes, strict=True)]
        if len(old) == len(new) == 1 and (expr := _expression(old[0], new[0])):
            x, y = expr
            # Tracing belongs to the statement entry, before either arm runs.
            if all(n.lineno == line for n, line in ((x, a.line), (y, b.line))):
                u, v = left.expr(x, a.line), right.expr(y, b.line)
                names, attrs = _vocabulary(expr, functions, tails)
                yield Site(path, owner, "expression", (u, v), names, attrs)
                return
        # Indenting a multiline literal changes its value. It can still be
        # transplanted intact without synthesizing a branch.
        unsafe = any(
            isinstance(n, (ast.Global, ast.Nonlocal, *SCOPES))
            or (isinstance(n, (ast.Constant, ast.JoinedStr)) and n.lineno != n.end_lineno)
            for node in (*old, *new)
            for n in ast.walk(node)
        )
        if unsafe:
            yield Site(path, owner, "scope", (a, b))
        else:
            names, attrs = _vocabulary(old + new, functions, tails)
            yield Site(path, owner, "statements", (a, b), names, attrs)

    def compare(nodes, owner, functions):
        a, b = nodes
        differences = difflib.SequenceMatcher(
            None, list(map(_shape, a)), list(map(_shape, b)), autojunk=False
        )
        for op, i, j, k, end in differences.get_opcodes():
            if op == "equal":
                continue
            if op == "replace" and j - i != end - k:
                # Adding a helper beside a changed method should not hide the
                # method. Ambiguous definitions cannot justify a match.
                for old, new in _matching_scopes(a[i:j], b[k:end]):
                    yield from compare(([old], [new]), owner, functions)
            if op == "replace" and j - i == end - k:
                for u, v in zip(range(i, j), range(k, end), strict=True):
                    x, y = a[u], b[v]
                    pair = ((u, u + 1), (v, v + 1))
                    if type(x) == type(y) and isinstance(x, SCOPES) and x.name == y.name:
                        prefix = owner + (".<locals>" if functions else "")
                        name = f"{prefix}.{x.name}" if prefix else x.name
                        yield from emit(nodes, pair, name, None, "scope")
                        if isinstance(x, FUNCTION) and _shape(x.args) != _shape(y.args):
                            continue
                        if _shape(x.decorator_list) != _shape(y.decorator_list):
                            spans = []
                            for s, fn in zip(sources, (x, y), strict=True):
                                pos = s.offsets[fn.lineno - 1]
                                first = (
                                    fn.decorator_list[0].lineno if fn.decorator_list else fn.lineno
                                )
                                spans.append(Span(s.offsets[first - 1], pos, first))
                            yield Site(path, name, "scope", tuple(spans))
                        valid = isinstance(x, FUNCTION) and not any(
                            isinstance(n, (ast.Global, ast.Nonlocal))
                            or isinstance(n, ast.Call)
                            and isinstance(n.func, ast.Name)
                            and n.func.id in {"exec", "eval", "locals", "globals"}
                            for f in (x, y)
                            for n in ast.walk(f)
                        )
                        if valid or isinstance(x, ast.ClassDef):
                            yield from compare((x.body, y.body), name, (x, y) if valid else None)
                        continue
                    suites = ("body", "orelse", "finalbody")
                    if (
                        functions
                        and type(x) == type(y)
                        and any(hasattr(x, s) for s in suites)
                        and not _different_header(x, y, suites)
                    ):
                        for s in suites:
                            if getattr(x, s, None) and getattr(y, s, None):
                                yield from compare((getattr(x, s), getattr(y, s)), owner, functions)
                        yield from emit(nodes, pair, owner, None, "scope")
                    else:
                        yield from emit(nodes, pair, owner, functions, "statements")
            if op != "replace" or j - i != end - k or j - i > 1:
                yield from emit(nodes, ((i, j), (k, end)), owner, functions, "statements")

    yield from compare((left.root.body, right.root.body), "", None)


def locate(base, donor):
    result = {}
    for p in sorted(base):
        a, b = base[p], donor.get(p)
        if not p.endswith(".py") or not a or not b or a == b or max(len(a), len(b)) > MAX_SOURCE:
            continue
        try:
            for site in _sites(p, (Source(a), Source(b))):
                if site.size() <= MAX_RANGE:
                    result.setdefault((p, site.spans), site)
                if len(result) >= LIMIT:
                    break
        except (ValueError, SyntaxError, RecursionError, OverflowError):
            continue
        if len(result) >= LIMIT:
            break
    return list(result.values())
