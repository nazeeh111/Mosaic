"""Find return expressions that different patches hide behind a shared fallback."""

from __future__ import annotations

import ast
import copy
from collections import Counter, defaultdict

from mosaic.propagation import _parse, _span
from mosaic.workspace import digest


def bodies(text):
    """Match unique top-level functions or methods by owner, signature and decorators."""
    module = _parse(text)
    if module is None:
        return
    classes = [n for n in module.body if isinstance(n, ast.ClassDef)]
    names = Counter(c.name for c in classes)
    for scope in [module, *(c for c in classes if names[c.name] == 1)]:
        definitions = [n for n in scope.body if isinstance(n, ast.FunctionDef)]
        counts = Counter(fn.name for fn in definitions)
        for fn in definitions:
            if counts[fn.name] != 1:
                continue
            key = (
                getattr(scope, "name", None),
                fn.name,
                ast.dump(fn.args),
                tuple(map(ast.dump, fn.decorator_list)),
            )
            yield key, fn, fn.body[int(ast.get_docstring(fn) is not None) :]


def binding(body, fallback):
    """Return the expression before the fallback, and whether it needed editing."""
    alias = None
    if len(body) == 3:
        assign = body[0]
        if not (
            isinstance(assign, ast.Assign)
            and len(assign.targets) == 1
            and isinstance(assign.targets[0], ast.Name)
        ):
            return
        alias = assign.targets[0].id, assign.value
        body = body[1:]
    if len(body) == 1 and isinstance(body[0], ast.Return):
        expr = body[0].value
        if (
            isinstance(expr, ast.BoolOp)
            and isinstance(expr.op, ast.Or)
            and len(expr.values) == 2
            and ast.dump(expr.values[1]) == fallback
        ):
            return "boolean", expr.values[0], False
        if isinstance(expr, ast.IfExp) and ast.dump(expr.orelse) == fallback:
            return "ternary", expr.body, False
        if (
            isinstance(expr, ast.Call)
            and len(expr.args) >= 2
            and not expr.keywords
            and ast.dump(expr.args[-1]) == fallback
        ):
            term = copy.copy(expr)
            term.args = expr.args[:-1]
            return "argument", term, True
    if not body or not isinstance(body[0], ast.If):
        return
    head = body[0]
    if head.orelse and len(body) != 1:
        return
    rest = head.orelse or body[1:]
    if not (
        len(rest) == len(head.body) == 1
        and isinstance(rest[0], ast.Return)
        and rest[0].value is not None
        and ast.dump(rest[0].value) == fallback
        and isinstance(head.body[0], ast.Return)
    ):
        return
    node = head.body[0].value
    if alias is None:
        return "branch", node, False
    if isinstance(node, ast.Name) and node.id == alias[0]:
        return "assignment", alias[1], False


def discover(base, inputs):
    """Count distinct input trees and retain locations for every expression."""
    groups = defaultdict(dict)
    sites = {}
    for path, original in sorted(base.items()):
        if not original or not path.endswith(".py"):
            continue
        old = {
            k: body[0].value
            for k, _, body in bodies(original)
            if len(body) == 1 and isinstance(body[0], ast.Return) and body[0].value is not None
        }
        for oid, tree in sorted(inputs.items()):
            text = tree[path]
            if not text or text == original:
                continue
            for k, fn, body in bodies(text):
                if k not in old:
                    continue
                fallback = ast.dump(old[k])
                match = binding(body, fallback)
                if not match:
                    continue
                kind, term, cut = match
                if term is None or ast.dump(term) == fallback:
                    continue
                names = {n.arg for n in (*fn.args.posonlyargs, *fn.args.args, *fn.args.kwonlyargs)}
                if any(
                    isinstance(
                        n,
                        (
                            ast.Lambda,
                            ast.NamedExpr,
                            ast.Yield,
                            ast.YieldFrom,
                            ast.comprehension,
                            ast.Await,
                            ast.Starred,
                        ),
                    )
                    or isinstance(n, ast.Name)
                    and n.id not in names
                    for n in ast.walk(term)
                ):
                    continue
                if cut:
                    try:
                        value = ast.unparse(term)
                    except (RecursionError, ValueError, OverflowError):
                        continue
                else:
                    start, end = _span(text, term)
                    value = text[start:end]
                if len(value) > 512 or "\n" in value:
                    continue
                group = path, k, ast.dump(term)
                groups[group][oid] = (kind, term.lineno, cut, value)
                sites[group] = old[k]
    for group, origins in groups.items():
        path, k, expr = group
        source = min(origins, key=lambda oid: (origins[oid][2], len(origins[oid][3]), oid))
        term = origins[source][3]
        start, end = _span(base[path], sites[group])
        text = base[path][:start] + term + base[path][end:]
        tree = base | {path: text}
        # Check that source slicing and expression precedence preserved the submitted term.
        target = next((b for key, _, b in bodies(text) if key == k), None)
        if (
            not (
                target
                and isinstance(target[0], ast.Return)
                and target[0].value is not None
                and ast.dump(target[0].value) == expr
            )
            or digest(tree) in inputs
        ):
            continue
        yield (
            tree,
            {
                "source": source,
                "term": digest(term.encode()),
                "path": path,
                "line": sites[group].lineno,
                "support": {oid: list(details[:3]) for oid, details in origins.items()},
            },
        )


def proposals(base, inputs):
    """Require agreement across two syntactic forms and one unchanged expression."""
    results = []
    for tree, evidence in discover(base, inputs):
        origins = evidence["support"].values()
        kinds = {item[0] for item in origins}
        if len(kinds) < 2 or all(item[2] for item in origins):
            continue
        rank = (-len(kinds), -len(origins), evidence["path"], evidence["line"], evidence["term"])
        results.append((rank, tree, evidence))
    for _, tree, evidence in sorted(results, key=lambda r: r[0]):
        yield tree, evidence
