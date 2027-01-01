"""Render a conditional repair without changing the scope of either body."""

import ast
import re

from .switches import guard


def factor(yes, no, condition, params):
    """Share the common statements. Check both projections on the emitted syntax."""
    modules = [ast.parse(src) for src in (yes, no)]
    unsafe = (
        ast.Import,
        ast.ImportFrom,
        ast.ExceptHandler,
        ast.Match,
        ast.NamedExpr,
        ast.comprehension,
        ast.Lambda,
    )
    if any(isinstance(node, unsafe) for m in modules for node in ast.walk(m)):
        return None

    # A binding introduced only on one side can shadow the other side's global.
    bindings = [
        {s.id for s in ast.walk(m) if isinstance(s, ast.Name) and not isinstance(s.ctx, ast.Load)}
        - set(params)
        for m in modules
    ]
    if bindings[0] != bindings[1]:
        return None
    a, b = [m.body[:] for m in modules]
    start = []
    end = []
    while a and b and ast.dump(a[0]) == ast.dump(b[0]):
        start.append(a.pop(0))
        b.pop(0)
    while a and b and ast.dump(a[-1]) == ast.dump(b[-1]):
        end.insert(0, a.pop())
        b.pop()
    if not a or not b:
        return None
    # Even if the prefix changes the parameters, select at function entry.
    top = ast.parse("_mosaic_branch = " + condition).body if start else []
    flag = ast.parse("_mosaic_branch" if start else condition, mode="eval").body
    kind = "block"
    replacement = ast.If(flag, a, b)
    if len(a) == len(b) == 1:
        x, y = a[0], b[0]
        if (
            isinstance(x, ast.If)
            and isinstance(y, ast.If)
            and ast.dump(x) == ast.dump(ast.If(x.test, y.body, y.orelse))
        ):
            kind = "test"
            replacement = ast.If(ast.IfExp(flag, x.test, y.test), x.body, x.orelse)
        if isinstance(x, ast.Return) and isinstance(y, ast.Return) and x.value and y.value:
            kind = "value"
            replacement = ast.Return(ast.IfExp(flag, x.value, y.value))
    if kind == "block" and not (start or end):
        return None
    result = ast.unparse(ast.Module(top + start + [replacement] + end, type_ignores=[]))
    if kind == "test":
        # Python permits "if x if p else y:", but the outer parentheses
        # make the scope visible when reviewing the patch.
        line = ast.parse(result).body[len(top) + len(start)].lineno - 1
        lines = result.splitlines()
        if lines[line].startswith("if ") and lines[line].endswith(":"):
            lines[line] = "if (" + lines[line][3:-1] + "):"
            result = "\n".join(lines)
    for left, original in zip((True, False), modules, strict=True):
        parsed = ast.parse(result).body
        if top and ast.dump(parsed.pop(0)) != ast.dump(top[0]):
            return None
        branch = parsed[len(start)]
        if kind == "block":
            test = branch.test
            parsed[len(start) : len(start) + 1] = branch.body if left else branch.orelse
        else:
            choice = getattr(branch, kind)
            test = choice.test
            setattr(branch, kind, choice.body if left else choice.orelse)
        if ast.dump(test) != ast.dump(flag) or ast.dump(
            ast.Module(parsed, type_ignores=[])
        ) != ast.dump(original):
            return None
    return result.splitlines()


def render(signature, bodies, plan):
    """Run a single branch. Preserve local scope when names could clash."""
    prefix, suffix, indent, params = signature
    when = plan["when"]
    if not when:
        raise ValueError("a constant condition requires the contributed file")
    keys = [(tuple(key), 0) for key, _ in when]
    terms = [(i, sign) for i, (_, sign) in enumerate(when)]
    condition = guard(keys, terms, params, "_mosaic_")
    lines = []
    imports = sorted(set(re.findall(r"_mosaic_([a-z]+)\(", condition)))
    if imports:
        lines.append("from builtins import " + ", ".join(f"{s} as _mosaic_{s}" for s in imports))

    def shifted(text):
        # The bodies are already parsed and unparsed. Newlines inside
        # strings have been escaped, so reindentation preserves the value.
        return [indent + s if s else "" for s in text.splitlines()]

    a, b = bodies[plan["yes"]], bodies[plan["no"]]
    nl = "\r\n" if prefix.endswith("\r\n") else "\n"

    def finish(body):
        code = prefix + "".join((indent + line if line else "") + nl for line in body) + suffix
        compile(code, "branch.py", "exec")
        return code

    if shared_body := factor(a, b, condition, params):
        return finish([*lines, *shared_body])
    nodes = [list(ast.walk(ast.parse(src))) for src in (a, b)]
    names = [{n.id for n in branch if isinstance(n, ast.Name)} for branch in nodes]
    shared = (names[0] & names[1]) - set(params)
    nested = any(
        isinstance(n, (ast.Import, ast.ImportFrom, ast.ExceptHandler, ast.Match))
        or isinstance(n, ast.Name)
        and n.id in shared
        and not isinstance(n.ctx, ast.Load)
        for branch in nodes
        for n in branch
    )
    if nested:
        args = ", ".join(params)
        for label, body in (("yes", a), ("no", b)):
            lines += [f"def _mosaic_{label}({args}):", *shifted(body), ""]
        a, b = f"return _mosaic_yes({args})", f"return _mosaic_no({args})"
    lines.extend([f"if {condition}:", *shifted(a), "else:", *shifted(b)])
    return finish(lines)
