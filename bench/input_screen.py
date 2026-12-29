"""Find fingerprints and source positions of unlabelled questions. Never run the command."""

from __future__ import annotations

import ast
import re
import warnings
from collections import Counter, defaultdict

from .evidence import ROOT, read, require, sha

# Narrow shell syntax with no command, parameter or arithmetic substitution.
SINGLE = re.compile(r"python3? -c '([^']*)'")
DOUBLE = re.compile(r'python3? -c "((?:[^"$`\\]|\\["\\])*)"')
# A syntactic filter selected after inspecting this corpus. No runtime safety claim.
EXPORTS = {
    "requests": "Request Session",
    "django.utils.dateparse": "parse_duration",
    "sympy": (
        "Symbol symbols Max Min Add Mul Eq Ne Limit Point FiniteSet ProductSet Interval I S "
        "Integer Rational Pow Integral Derivative Subs sin cos Abs latex pretty simplify sstr "
        "ConditionSet Contains Lambda imageset Piecewise Mod oo pi"
    ),
    "sympy.abc": "x y z t",
    "sympy.physics.quantum": "IdentityOperator Ket Operator",
}
MEMBERS = {
    "requests": "prepare prepare_request headers body url",
    "django": "",
    "sympy": "Reals doit subs rewrite intersect flatten has free_symbols is_zero is_real args",
}


def literal(cmd):
    m = SINGLE.fullmatch(cmd)
    if m:
        return m[1]
    m = DOUBLE.fullmatch(cmd)
    if m:
        return re.sub(r'\\(["\\])', r"\1", m[1])
    raise ValueError("shell or compound command")


def parse(body, package):
    if len(body) > 15000 or "\x00" in body:
        raise ValueError("size or NUL")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        try:
            module = ast.parse(body)
        except (ValueError, SyntaxError, RecursionError) as exc:
            raise ValueError("invalid Python") from exc
    imports = set()
    for node in ast.walk(module):
        if isinstance(node, ast.ImportFrom) and node.module:
            imports.add(node.module.split(".")[0])
        elif isinstance(node, ast.Import):
            imports.update(a.name.split(".")[0] for a in node.names)
    if package not in imports:
        raise ValueError("no explicit package import")
    return module


def review(module, package):
    """Reject an entire command if any statement or name is outside the represented subset."""
    env = {}
    results = []
    allowed = set(EXPORTS.get(package, "").split() + MEMBERS.get(package, "").split())

    def bind(key, value):
        if key in env or key in {"print", "repr", "str", "type"} or key.startswith("_"):
            raise ValueError("shadowing or reserved binding")
        env[key] = value

    def encode(node):
        # Resolve aliases to a bounded digest of the expression tree. Never evaluate values.
        match node:
            case ast.Name(id=name):
                if name in env:
                    return env[name]
                if name in {"repr", "str", "type"}:
                    return ("builtin", name)
                raise ValueError("unresolved name")
            case ast.Attribute(value=obj, attr=attr) if attr in allowed:
                return ("attr", encode(obj), attr)
            case ast.Constant(value=v) if isinstance(v, (str, int, float, bool, type(None))):
                if len(repr(v)) > 256:
                    raise ValueError("oversize literal")
                return ("literal", repr(v))
            case ast.List(elts=elts) | ast.Tuple(elts=elts) | ast.Set(elts=elts):
                return (type(node).__name__, *map(encode, elts))
            case ast.Dict(keys=keys, values=values) if None not in keys:
                return (
                    "dict",
                    *((encode(k), encode(v)) for k, v in zip(keys, values, strict=True)),
                )
            case ast.UnaryOp(op=ast.UAdd() | ast.USub(), operand=x):
                return (type(node.op).__name__, encode(x))
            case ast.BinOp(
                op=ast.Add() | ast.Sub() | ast.Mult() | ast.Pow() | ast.Div(), left=x, right=y
            ):
                return (type(node.op).__name__, encode(x), encode(y))
            case ast.Subscript(value=obj, slice=sub):
                return ("item", encode(obj), encode(sub))
            case ast.Call(func=ast.Name() | ast.Attribute() as f, args=args, keywords=kw) if all(
                k.arg and not k.arg.startswith("_") for k in kw
            ):
                if isinstance(f, ast.Name):
                    if f.id in {"repr", "str", "type"} and (kw or len(args) != 1):
                        raise ValueError("unexpected builtin form")
                    if f.id in env and env[f.id][0] != "import":
                        raise ValueError("indirect call")
                if len({k.arg for k in kw}) != len(kw):
                    raise ValueError("duplicate keyword")
                return (
                    "call",
                    encode(f),
                    tuple(map(encode, args)),
                    tuple(("keyword", k.arg, encode(k.value)) for k in kw),
                )
        raise ValueError("unsupported expression " + type(node).__name__)

    def compact(expr):
        # Bind references once. Preserve input structure, bound repeated use, and propagate flags.
        value = encode(expr)
        if value[0] == "ref":
            return value

        def flags(item):
            if not isinstance(item, tuple):
                return set()
            if len(item) == 3 and item[0] == "ref":
                return set(item[2])
            found = set().union(*(flags(x) for x in item))
            if len(item) in (2, 4) and item[0] in {"import", "call"}:
                found.add(item[0])
            return found

        return ("ref", sha(repr(value).encode()), tuple(sorted(flags(value))))

    if sum(1 for _ in ast.walk(module)) > 350:
        raise ValueError("oversize tree")
    for i, stmt in enumerate(module.body):
        match stmt:
            case ast.Import(names=names):
                for a in names:
                    if a.name != package or a.name not in EXPORTS:
                        raise ValueError("outside module")
                    bind(a.asname or a.name, ("import", package))
            case ast.ImportFrom(module=mod, level=0, names=names) if mod:
                if mod not in EXPORTS or mod.split(".")[0] != package:
                    raise ValueError("outside module")
                for a in names:
                    if a.name not in EXPORTS[mod].split():
                        raise ValueError("unknown export or wildcard")
                    bind(a.asname or a.name, ("import", mod + "." + a.name))
            case ast.Assign(targets=[ast.Name(id=name)], value=value):
                bind(name, compact(value))
            case ast.Expr(value=ast.Call(func=ast.Name(id="print"), args=args, keywords=[])):
                for j, arg in enumerate(args):
                    _, fingerprint, flags = compact(arg)
                    if flags == ("call", "import"):
                        results.append(
                            {
                                "statement": i,
                                "argument": j,
                                "span": [
                                    arg.lineno,
                                    arg.col_offset,
                                    arg.end_lineno,
                                    arg.end_col_offset,
                                ],
                                "id": fingerprint,
                                "ast": sha(ast.dump(arg).encode()),
                            }
                        )
            case _:
                raise ValueError("unsupported statement " + type(stmt).__name__)
    if not results:
        raise ValueError("no printable call")
    return results


def screen(key, pin, data):
    if not re.fullmatch(r"[A-Za-z0-9_-]+-\d+", key):
        raise ValueError("unexpected trajectory key")
    package = key.split("__")[-1].rsplit("-", 1)[0].replace("-", "_")
    path = data / "new" / (key.rsplit("-", 1)[1] + ".traj.json")
    require(sha(path.read_bytes()) == pin["trace"], "different trajectory")
    messages = read(path)["messages"]
    actions = []
    ids = Counter()
    responses = defaultdict(list)
    for i, m in enumerate(messages):
        extra = m.get("extra") or {}
        if m["role"] == "assistant":
            for j, a in enumerate(extra.get("actions", [])):
                ids[a.get("tool_call_id")] += 1
                if isinstance(a.get("command"), str):
                    actions.append((i, j, a.get("tool_call_id"), a["command"]))
        elif m["role"] == "tool":
            responses[m.get("tool_call_id")].append((i, extra.get("returncode")))
    misses = Counter()
    queued = []
    for i, j, call, cmd in actions:
        if not re.match(r"^python3? -c ", cmd):
            misses["not direct python -c"] += 1
            continue
        try:
            if not call or ids[call] != 1 or len(responses[call]) != 1:
                raise ValueError("unpaired")
            ((reply, status),) = responses[call]
            if reply <= i or type(status) is not int or status != 0:
                raise ValueError("missing successful exit")
            body = literal(cmd)
            module = parse(body, package)
            arguments = review(module, package)
        except ValueError as exc:
            misses[str(exc)] += 1
        else:
            queued.append(
                {
                    "message": i,
                    "action": j,
                    "response": reply,
                    "source": sha(cmd.encode()),
                    "python": sha(body.encode()),
                    "ast": sha(ast.dump(module).encode()),
                    "observations": arguments,
                }
            )
    if len(queued) + sum(misses.values()) != len(actions):
        raise ValueError("missing command")
    return {
        "trace": pin["trace"],
        "actions": len(actions),
        "omitted_by_first_reason": dict(misses),
        "review_only": queued,
        "distinct_inputs": len({x["id"] for q in queued for x in q["observations"]}),
    }


def collect(data):
    pins = read(ROOT / "excerpt-inputs.json")
    return {key: screen(key, pin, data) for key, pin in pins.items() if pin["stage"] == "python"}
