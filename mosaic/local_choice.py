"""Select at one differing expression using a test already in both functions."""

from __future__ import annotations

import ast
import warnings

from .propagation import _span


def selectors(fn, shadowed):
    """Only inspect an unchanged parameter, never repeat a call or a lookup."""
    bound = {a.arg for a in (*fn.args.posonlyargs, *fn.args.args, *fn.args.kwonlyargs)}
    stable = bound - shadowed

    def atoms(n):
        if isinstance(n, ast.BoolOp):
            for item in n.values:
                yield from atoms(item)
            return
        name = n
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.Not):
            name = n.operand
        elif isinstance(n, ast.Compare) and len(n.ops) == 1:
            name = n.left
            rhs = n.comparators[0]
            if not (
                isinstance(
                    n.ops[0],
                    (ast.Is, ast.IsNot, ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE),
                )
                and isinstance(rhs, ast.Constant)
                and (rhs.value is None or type(rhs.value) in (bool, int, str))
                and (type(rhs.value) is not int or rhs.value.bit_length() <= 128)
                and (type(rhs.value) is not str or len(rhs.value) <= 32)
            ):
                return
        if isinstance(name, ast.Name) and name.id in stable:
            yield name.id, n

    result = {}
    for node in ast.walk(fn):
        if isinstance(node, (ast.If, ast.IfExp)):
            for name, test in atoms(node.test):
                result.setdefault(ast.dump(test), (name, test))
    return result


def difference(a, b):
    """Follow the unique differing field down to the smallest common expression."""

    def key(value):
        if isinstance(value, ast.AST):
            return ast.dump(value)
        if isinstance(value, list):
            return tuple(map(key, value))
        return type(value), value

    if key(a) == key(b):
        return
    route = []
    point = None
    while type(a) is type(b) or isinstance(a, ast.expr) and isinstance(b, ast.expr):
        if isinstance(a, ast.expr) and isinstance(b, ast.expr):
            point = (a, b, tuple(route))
        if type(a) is not type(b):
            break
        if isinstance(a, ast.AST):
            branches = [(k, x, getattr(b, k)) for k, x in ast.iter_fields(a)]
        elif isinstance(a, list) and len(a) == len(b):
            branches = [(i, x, b[i]) for i, x in enumerate(a)]
        else:
            break
        changed = [(k, x, y) for k, x, y in branches if key(x) != key(y)]
        if len(changed) != 1:
            break
        k, a, b = changed[0]
        route.append(k)
    return point


def _projects(text, route, left, right, predicate):
    """Both specializations of the actual, reparsed function must be exact."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        module = ast.parse(text)
        compile(module, "<conditional>", "exec", dont_inherit=True)
    (fn,) = [n for n in module.body if isinstance(n, ast.FunctionDef) and n.name == left.name]
    node = fn
    for k in route[:-1]:
        node = node[k] if isinstance(k, int) else getattr(node, k)
    pos = route[-1]
    choice = node[pos] if isinstance(pos, int) else getattr(node, pos)
    if not isinstance(choice, ast.IfExp) or ast.dump(choice.test) != ast.dump(predicate):
        return False
    for side, parent in [(choice.body, left), (choice.orelse, right)]:
        if isinstance(pos, int):
            node[pos] = side
        else:
            setattr(node, pos, side)
        if ast.dump(fn) != ast.dump(parent):
            return False
    return True


def names_at(fn, route):
    """For a changed literal, find the nearest enclosing expression with a name."""
    node = fn
    context = []
    for field in route:
        node = node[field] if isinstance(field, int) else getattr(node, field)
        if isinstance(node, ast.expr):
            context.append(node)
    for expression in reversed(context):
        names = {n.id for n in ast.walk(expression) if isinstance(n, ast.Name)}
        if names:
            return names
    return set()


def render(host, donor, i, j, route, pred, value):
    # A call argument may already have all the grouping it needs. Accept
    # the shortest layout only if both complete functions round trip.
    left, right = host.source[:i], host.source[j:]
    options = [left + value + right, left + "(" + value + ")" + right]
    if left.endswith("(") and right.startswith(")"):
        options.insert(0, left[:-1] + value + right[1:])
    for text in options:
        try:
            if _projects(text, route, host.fn, donor.fn, pred):
                return text
        except (ValueError, SyntaxError, IndexError, AttributeError, TypeError):
            continue


def alternatives(host, donor):
    """Each proposal has one condition and one point of divergence."""
    shared = host.conditions.keys() & donor.conditions.keys()
    if not shared:
        return
    try:
        point = difference(host.fn, donor.fn)
        if not point:
            return
        a, b, route = point
        if not route or route[0] != "body" or len(route) > 32:
            return
        values = [*ast.walk(a), *ast.walk(b)]
        if len(values) > 64 or any(
            isinstance(n, (ast.Store, ast.Del, ast.Starred, ast.comprehension, ast.NamedExpr))
            for n in values
        ):
            return
        names = names_at(host.fn, route) | names_at(donor.fn, route)
        i, j = _span(host.source, a)
        start, stop = _span(donor.source, b)
        if (
            j - i > 256
            or stop - start > 256
            or a.lineno != a.end_lineno
            or b.lineno != b.end_lineno
        ):
            return

        def order(key):
            _, pred = host.conditions[key]
            return len(ast.unparse(pred)), pred.lineno, pred.col_offset, key

        count = 0
        for key in sorted(shared, key=order):
            name, pred = host.conditions[key]
            if name not in names or pred in values or donor.conditions[key][1] in values:
                continue
            expr = ast.IfExp(pred, a, b)
            value = ast.unparse(expr)
            if len(value) > 256:
                continue
            text = render(host, donor, i, j, route, pred, value)
            if text is not None:
                yield (
                    text,
                    start,
                    stop,
                    b.lineno,
                    a.lineno,
                    {"kind": "choice", "condition": ast.unparse(pred), "line": pred.lineno},
                )
                count += 1
                if count == 3:
                    break
    except (ValueError, OverflowError, RecursionError):
        # An invalid location or a change in precedence cannot be a proposal.
        return


def limits(host, donor):
    """A parameter and an additive displacement supply two candidate bounds.

    Use only a direct operand of the changed expression. Preserve the second
    operand on ties, even if Python would compare equal across types.
    """
    try:
        point = difference(host.fn, donor.fn)
        if not point:
            return
        original, moved, route = point
        if (
            not route
            or route[0] != "body"
            or len(route) > 32
            or not isinstance(original, ast.Name)
            or not isinstance(original.ctx, ast.Load)
            or not isinstance(moved, ast.BinOp)
            or not isinstance(moved.op, (ast.Add, ast.Sub))
            or moved.lineno != moved.end_lineno
        ):
            return
        arg, bound = moved.left, moved.right
        if isinstance(moved.op, ast.Add) and ast.dump(original) == ast.dump(bound):
            arg, bound = bound, arg
        if ast.dump(original) != ast.dump(arg):
            return
        params = host.fn.args
        blocked = host.shadowed | donor.shadowed
        stable = {p.arg for p in (*params.posonlyargs, *params.args, *params.kwonlyargs)} - blocked
        if original.id not in stable:
            return
        if isinstance(bound, ast.Name):
            if bound.id not in stable or bound.id == arg.id:
                return
        elif not (
            isinstance(bound, ast.Constant)
            and type(bound.value) is int
            and bound.value.bit_length() <= 128
        ):
            return

        i, j = _span(host.source, original)
        start, stop = _span(donor.source, bound)
        value = donor.source[start:stop]
        if len(value) > 64:
            return
        for operation in ("min", "max"):
            if operation in blocked:
                continue
            term = f"{operation}({value}, {host.source[i:j]})"
            text = host.source[:i] + term + host.source[j:]
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", SyntaxWarning)
                compile(text, "<limit>", "exec", dont_inherit=True)
            yield (
                text,
                start,
                stop,
                bound.lineno,
                original.lineno,
                {"kind": "limit", "operation": operation},
            )
    except (ValueError, SyntaxError, RecursionError, OverflowError):
        return
