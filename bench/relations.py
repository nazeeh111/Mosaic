"""Learn relations from a failed implementation, with a separate SymPy source adapter."""

from __future__ import annotations

import ast
from textwrap import indent

from .evidence import require
from .partial_logic import emit, learn
from .promotion import classes, methods
from .rebuild_promotion import EQUALITY, TYPES
from .verify_promotion import GRADE, PUBLIC, read_gz

RELATIONAL = "sympy/core/relational.py"
PRIMARY = ("local", "converted", "general")
OTHERS = ("single", "boolean", "without-strict", "without-guard")


def extract(cases):
    """Training uses returned values for inputs and native set relations for labels."""
    rows = []
    for i, row in enumerate(cases):
        x = row["observed"]
        values = []
        for field in ("PF.subset", "FP.subset"):
            token = x[field]
            require(
                token in ("agree_true", "disagree_true", "agree_false", "disagree_false"),
                "unresolved directional result",
            )
            values.append(token.endswith("_true"))
        label = row["expected"]
        require(
            label in ("equal", "proper_subset", "proper_superset", "incomparable"), "unknown label"
        )
        outputs = tuple(s == label for s in ("equal", "proper_subset", "proper_superset"))
        size = sum(map(len, row["factors"])) + len(row["explicit"])
        rows.append((size, i, tuple(values), outputs))
    return [(args, outputs, i) for _, i, args, outputs in sorted(rows)]


def fit():
    old = read_gz(PUBLIC)
    key = old["plan"]["proposals"]["joint"]
    grades = read_gz(GRADE)
    require(grades["pin"]["public"] == old["seal"], "different training table")
    cases = grades["panel-first-" + key]["answers"]["cases"]
    result = learn(extract(cases))
    require(result["status"] == "complete", "insufficient examples")
    return result


def _before(source, blocks):
    lines = source.splitlines(True)
    for n, code in sorted(blocks, reverse=True):
        lines.insert(n - 1, code)
    return "".join(lines)


def _strict(code, terms, boolean):
    """Restrict the change to comparisons involving the transferred representation."""
    base = methods(classes(ast.parse(code))["Set"])
    additions = []
    for i, name in enumerate(("is_proper_subset", "is_proper_superset"), start=1):
        fn = base[name]
        (target,) = [n for n in ast.walk(fn) if isinstance(n, ast.Return)]
        require(
            target.col_offset == 12 and isinstance(target.value, ast.BoolOp),
            "different strict check",
        )
        expression = emit(
            terms[i], "self.is_subset(other)", "other.is_subset(self)", boolean=boolean
        )
        additions.append(
            (
                target.lineno,
                indent(
                    "if isinstance(self, ProductSet) or isinstance(other, ProductSet):\n"
                    f"    return {expression}\n",
                    " " * 12,
                ),
            )
        )
    return _before(code, additions)


def _relation(code, term, variant):
    (fallback,) = [
        fn
        for fn in ast.parse(code).body
        if isinstance(fn, ast.FunctionDef)
        and fn.name == "_eval_is_eq"
        and [ast.unparse(d) for d in fn.decorator_list] == ["dispatch(Set, Set)"]
    ]
    (end,) = fallback.body
    require(isinstance(end, ast.Return) and ast.unparse(end) == "return None", "different fallback")
    expr = emit(term, "lhs.is_subset(rhs)", "rhs.is_subset(lhs)", boolean=variant == "boolean")
    body = f"return tfn[{expr}]\n"
    if variant == "general":
        lines = code.splitlines(True)
        lines[end.lineno - 1] = indent(body, "    ")
        return "".join(lines)
    if variant == "converted":
        body = (
            "a = lhs.rewrite(FiniteSet) if isinstance(lhs, ProductSet) else lhs\n"
            "b = rhs.rewrite(FiniteSet) if isinstance(rhs, ProductSet) else rhs\n"
            "if not isinstance(a, ProductSet) and not isinstance(b, ProductSet):\n"
            "    known = _eval_is_eq(a, b)\n"
            "    if known is not None:\n"
            "        return known\n"
        ) + body
    block = "    if isinstance(lhs, ProductSet) or isinstance(rhs, ProductSet):\n" + indent(
        body, "        "
    )
    return _before(code, [(end.lineno, block)])


def _guard(code):
    fn = methods(classes(ast.parse(code))["Equality"])["_eval_simplify"]
    require(fn.body[0].col_offset == 8 and not ast.get_docstring(fn), "different equality method")
    block = (
        "        from sympy.sets.sets import Set\n"
        "        if isinstance(self.lhs, Set) and isinstance(self.rhs, Set):\n"
        "            return self\n"
    )
    return _before(code, [(fn.body[0].lineno, block)])


def proposals(previous, solution):
    terms = [e["term"] for e in solution["expressions"]]
    for label in PRIMARY + OTHERS:
        tree = previous["single" if label == "single" else "override"].copy()
        if label != "without-strict":
            tree[TYPES] = _strict(tree[TYPES], terms, label == "boolean")
        tree[EQUALITY] = _relation(tree[EQUALITY], terms[0], label)
        if label != "without-guard":
            tree[RELATIONAL] = _guard(tree[RELATIONAL])
        for path, source in tree.items():
            compile(source, path, "exec", dont_inherit=True)
        yield label, tree
