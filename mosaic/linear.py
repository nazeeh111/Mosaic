"""Small, exact implication proofs for integer arithmetic in combined programs.

Each row (a, ..., c) represents a*x + ... + c >= 0. Strict comparisons
use an integer gap of one. Only a checked contradiction licenses a rewrite.
"""

from __future__ import annotations

import ast
import itertools
import math

MAX_TERMS = 16


class Unsupported(ValueError):
    """The bounded prover has no answer."""


def require(condition):
    if not condition:
        raise Unsupported


def add(a, b, p=1, q=1):
    return tuple(p * x + q * y for x, y in zip(a, b, strict=True))


def ge(a, b, strict=False):
    v = add(a, b, 1, -1)
    return (*v[:-1], v[-1] - int(strict))


def constant(n, value):
    return (0,) * n + (value,)


def arguments(n):
    return [tuple(int(i == j) for i in range(n + 1)) for j in range(n)]


def linear(expr, env, n):
    if isinstance(expr, ast.Name) and expr.id in env:
        return env[expr.id]
    if isinstance(expr, ast.Constant) and type(expr.value) is int and expr.value.bit_length() <= 32:
        return constant(n, expr.value)
    if isinstance(expr, ast.UnaryOp) and isinstance(expr.op, ast.USub):
        return tuple(-v for v in linear(expr.operand, env, n))
    if isinstance(expr, ast.BinOp) and isinstance(expr.op, (ast.Add, ast.Sub)):
        return add(
            linear(expr.left, env, n),
            linear(expr.right, env, n),
            1,
            1 if isinstance(expr.op, ast.Add) else -1,
        )
    raise Unsupported


def paths(params, body, shape):
    """Split straight-line integer functions into affine leaves and path conditions."""
    module = ast.parse(body)
    require(len(list(ast.walk(module))) <= 160)
    n = len(params)
    nodes = 0

    def visit(stmts, env, guards):
        nonlocal nodes
        nodes += 1
        require(stmts and nodes <= 96)
        first, *rest = stmts
        if isinstance(first, ast.If):
            t = first.test
            require(
                isinstance(t, ast.Compare)
                and len(t.ops) == 1
                and isinstance(t.ops[0], (ast.Lt, ast.Gt, ast.LtE, ast.GtE))
            )
            a, b = linear(t.left, env, n), linear(t.comparators[0], env, n)
            if isinstance(t.ops[0], (ast.Lt, ast.LtE)):
                a, b = b, a
            strict = isinstance(t.ops[0], (ast.Lt, ast.Gt))
            yield from visit(first.body + rest, env, [*guards, ge(a, b, strict)])
            yield from visit(first.orelse + rest, env, [*guards, ge(b, a, not strict)])
        elif isinstance(first, ast.Return):
            value = first.value
            if shape:
                require(isinstance(value, {"list": ast.List, "tuple": ast.Tuple}[shape]))
                items = value.elts
            else:
                items = [value]
            yield guards, [linear(item, env, n) for item in items]
        else:
            if (
                isinstance(first, ast.Assign)
                and len(first.targets) == 1
                and isinstance(first.targets[0], ast.Name)
            ):
                name = first.targets[0].id
                val = linear(first.value, env, n)
            elif isinstance(first, ast.AugAssign) and isinstance(first.op, (ast.Add, ast.Sub)):
                require(isinstance(first.target, ast.Name))
                name = first.target.id
                val = add(
                    linear(first.target, env, n),
                    linear(first.value, env, n),
                    1,
                    1 if isinstance(first.op, ast.Add) else -1,
                )
            else:
                raise Unsupported
            yield from visit(rest, {**env, name: val}, guards)

    result = list(visit(module.body, dict(zip(params, arguments(n), strict=True)), []))
    require(len(result) <= 16)
    return result


def validate(constraints, weights):
    """Independent certificate check. No elimination or tolerances are needed."""
    if len(constraints) != len(weights) or any(type(w) is not int or w < 0 for w in weights):
        return False
    total = [
        sum(a * w for a, w in zip(row, weights, strict=True))
        for row in zip(*constraints, strict=True)
    ]
    return not any(total[:-1]) and total[-1] < 0


def refute(constraints):
    """Eliminate variables, retaining a nonnegative combination of the original rows."""
    size = len(constraints)
    require(0 < size <= 64)
    rows = {row: tuple(int(j == i) for j in range(size)) for i, row in enumerate(constraints)}
    n = len(constraints[0]) - 1
    while rows:
        for a, proof in rows.items():
            if not any(a[:-1]) and a[-1] < 0:
                require(validate(constraints, proof))
                return list(proof)
        order = []
        for j in range(n):
            pos = [a for a in rows if a[j] > 0]
            neg = [a for a in rows if a[j] < 0]
            if pos or neg:
                order.append((len(pos) * len(neg), j, pos, neg))
        require(order)
        count, j, pos, neg = min(order)
        require(count <= 512)
        kept = {a: w for a, w in rows.items() if not a[j]}
        for a, b in itertools.product(pos, neg):
            gcd = math.gcd(a[j], b[j])
            p, q = -b[j] // gcd, a[j] // gcd
            v = add(a, b, p, q)
            if v not in kept:
                kept[v] = add(rows[a], rows[b], p, q)
        rows = kept
    raise Unsupported


def conditions(programs, outer_max, terms, coordinate, minimum, leaves, assumptions):
    """Partition a disagreement into a union of systems of linear inequalities."""
    for choice in itertools.product(*programs):
        guards = [*assumptions, *(g for region, _ in choice for g in region)]
        outputs = [values[coordinate] for _, values in choice]
        for selected in leaves:
            region = [
                ge(v, selected) if minimum else ge(selected, v) for v in leaves if v != selected
            ]
            for higher in (True, False):
                # max(min(...)) > z needs one term whose members all exceed z.
                # For < z every term needs at least one small member. The dual
                # expression swaps these two quantifiers.
                groups = terms if outer_max == higher else itertools.product(*terms)
                for indices in groups:
                    witness = [
                        ge(outputs[i], selected, True) if higher else ge(selected, outputs[i], True)
                        for i in indices
                    ]
                    yield [*guards, *region, *witness]


def value(form, point):
    return sum(x * y for x, y in zip(form, (*point, 1), strict=True))


def proposals(programs, formula, indices, coordinate, samples):
    leaves = sorted({v[coordinate] for program in programs for _, v in program})
    require(1 <= len(leaves) <= MAX_TERMS)
    # A cheap counterexample sieve. These points cannot establish equality.
    checks = []
    for point in samples:
        outputs = [0] * len(indices)
        for j, program in enumerate(programs):
            entries = [
                v[coordinate] for guards, v in program if all(value(g, point) >= 0 for g in guards)
            ]
            require(len(entries) == 1)
            outputs[j] = value(entries[0], point)
        checks.append(
            (formula(dict(zip(indices, outputs, strict=True))), [value(v, point) for v in leaves])
        )
    for count in range(1, min(len(leaves), 3) + 1):
        for subset in itertools.combinations(range(len(leaves)), count):
            for op in (min, max) if count > 1 else (min,):
                if all(op(values[k] for k in subset) == expected for expected, values in checks):
                    yield op is min, [leaves[k] for k in subset]


def expression(params, coefficients):
    require(all(abs(v) <= 1 for v in coefficients[:-1]) and coefficients[-1].bit_length() <= 32)
    items = [(v, name) for v, name in zip(coefficients[:-1], params, strict=True) if v]
    items.sort(key=lambda term: term[0] < 0)
    if coefficients[-1]:
        items.append((coefficients[-1], str(abs(coefficients[-1]))))
    return (
        "".join(
            ((" - " if v < 0 else " + ") if i else ("-" if v < 0 else "")) + name
            for i, (v, name) in enumerate(items)
        )
        or "0"
    )


def shorten(params, bodies, formula, kind, domain):
    """Return a smaller integer expression and exact certificates, or abstain."""
    if domain not in ("integers", "nonnegative"):
        raise ValueError("unknown simplification domain")
    try:
        return _prove(params, bodies, formula, kind, domain)
    except (Unsupported, RecursionError, OverflowError, SyntaxError):
        return None


def _prove(params, bodies, formula, kind, domain):
    n = len(params)
    require(1 <= n <= 4 and len(set(params)) == n)
    indices = [i for i in range(len(bodies)) if formula.support >> i & 1]
    require(2 <= len(indices) <= 5 and len(formula.terms) <= 8)
    programs = [paths(params, bodies[i], kind) for i in indices]
    shapes = {len(v) for p in programs for _, v in p}
    require(len(shapes) == 1 and 1 <= next(iter(shapes)) <= 4)
    terms = [[j for j, i in enumerate(indices) if term >> i & 1] for term in formula.terms]
    require(math.prod(map(len, programs)) * (len(terms) + math.prod(map(len, terms))) <= 1024)
    assumptions = arguments(n) if domain == "nonnegative" else []
    samples = list(itertools.product((0, 1, 2, 5) if assumptions else (-2, -1, 0, 1, 3), repeat=n))
    outputs = []
    proof = []
    budget = 4096
    operations = set()
    for j in range(next(iter(shapes))):
        for minimum, leaves in proposals(programs, formula, indices, j, samples):
            try:
                exprs = [expression(params, form) for form in leaves]
                certificates = []
                for inequalities in conditions(
                    programs, formula.lower, terms, j, minimum, leaves, assumptions
                ):
                    budget -= 1
                    if budget < 0:
                        return None
                    certificates.append(refute(inequalities))
            except Unsupported:
                continue
            op = "min" if minimum else "max"
            if len(exprs) > 1:
                operations.add(op)
            outputs.append(
                exprs[0] if len(exprs) == 1 else "_mosaic_" + op + "(" + ", ".join(exprs) + ")"
            )
            proof.append(
                {"minimum": minimum, "leaves": list(map(list, leaves)), "weights": certificates}
            )
            break
        else:
            return None
    expression_text = ", ".join(outputs)
    if kind == "tuple":
        expression_text = "(" + expression_text + ("," if len(outputs) == 1 else "") + ")"
    if kind == "list":
        expression_text = "[" + expression_text + "]"
    lines = []
    if operations:
        lines.append(
            "from builtins import " + ", ".join(k + " as _mosaic_" + k for k in sorted(operations))
        )
    rendered = [*lines, "return " + expression_text]
    check_rendered(rendered, params, kind, proof)
    return rendered, {
        "domain": domain,
        "coordinates": proof,
        "systems": sum(len(p["weights"]) for p in proof),
    }


def check_rendered(lines, params, kind, proof):
    """Read the emitted arithmetic back as exact linear forms before trusting it."""
    *prefix, stmt = ast.parse("\n".join(lines)).body
    require(isinstance(stmt, ast.Return) and len(prefix) <= 1)
    allowed = set()
    if prefix:
        imported = prefix[0]
        require(
            isinstance(imported, ast.ImportFrom)
            and imported.module == "builtins"
            and not imported.level
        )
        for item in imported.names:
            require(
                item.name in ("min", "max")
                and item.asname == "_mosaic_" + item.name
                and item.asname not in params
            )
            allowed.add(item.asname)
    if kind:
        require(isinstance(stmt.value, {"tuple": ast.Tuple, "list": ast.List}[kind]))
        exprs = stmt.value.elts
    else:
        exprs = [stmt.value]
    require(len(exprs) == len(proof))
    env = dict(zip(params, arguments(len(params)), strict=True))
    for expr, claim in zip(exprs, proof, strict=True):
        if len(claim["leaves"]) == 1:
            terms = [expr]
        else:
            name = "_mosaic_min" if claim["minimum"] else "_mosaic_max"
            require(
                name in allowed
                and isinstance(expr, ast.Call)
                and not expr.keywords
                and isinstance(expr.func, ast.Name)
                and expr.func.id == name
            )
            terms = expr.args
        require([list(linear(t, env, len(params))) for t in terms] == claim["leaves"])
