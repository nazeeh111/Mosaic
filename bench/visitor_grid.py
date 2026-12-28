"""An independent noncommutative rendering check that works with the pinned Python 3.9."""

import json
import re
import sys

FORMATS = ("str", "ascii", "unicode", "latex")
SCALES = (-3, -1, 1, 3)
TERMS = (
    {"A": 1},
    {"AB": 1},
    {"ABC": 1},
    {"A": 1, "B": -1},
    {"AB": 1, "AC": 1},
    {"AC": 1, "BC": -1},
)
CONTEXTS = ({}, {"D": 1}, {"D": -1}, {"D": 1, "EF": -1})


def words(source):
    """Normalize only separator and parenthesis spelling, retaining all signs."""
    text = source.replace(r"\left", "").replace(r"\right", "").replace(r"\cdot", "*")
    simple = re.sub(r"[·⋅×]", "*", text)
    tokens = re.findall(r"\d+|[A-Z+*()\-]", simple)
    if not tokens or len(tokens) > 120 or "".join(tokens) != "".join(simple.split()):
        raise ValueError("unrecognized format")
    return tokens


def parse(tokens):
    """Read a tiny grammar without eval or any symbolic algebra implementation."""
    pos = 0

    def peek():
        return tokens[pos] if pos < len(tokens) else None

    def factor():
        nonlocal pos
        term = peek()
        if term in ("+", "-"):
            pos += 1
            multiplier = 1 if term == "+" else -1
            return {k: multiplier * n for k, n in factor().items()}
        if term == "(":
            pos += 1
            value = expression()
            if peek() != ")":
                raise ValueError("no closing parenthesis")
            pos += 1
            return value
        if not term or term in ("*", ")"):
            raise ValueError("no operand")
        pos += 1
        if term.isdigit():
            return {"": int(term)}
        return {term: 1}

    def product():
        nonlocal pos
        value = factor()
        while peek() not in (None, ")", "+", "-"):
            if peek() == "*":
                pos += 1
            right = factor()
            if len(value) * len(right) > 128:
                raise ValueError("too many terms")
            result = {}
            for left_key, x in value.items():
                for right_key, y in right.items():
                    k = left_key + right_key
                    result[k] = result.get(k, 0) + x * y
            value = result
        return value

    def expression():
        nonlocal pos
        value = product()
        while peek() in ("+", "-"):
            sign = 1 if peek() == "+" else -1
            pos += 1
            for k, n in product().items():
                value[k] = value.get(k, 0) + sign * n
        return value

    result = expression()
    if peek() is not None:
        raise ValueError("trailing input")
    return {k: v for k, v in result.items() if v}


def expected():
    for i, base in enumerate(TERMS):
        for scale in SCALES:
            for j, context in enumerate(CONTEXTS):
                value = {**{k: scale * v for k, v in base.items()}, **context}
                for printer in FORMATS:
                    yield f"{i}/{scale}/{j}/{printer}", value


def score(outcomes):
    targets = dict(expected())
    if targets.keys() != outcomes.keys():
        raise ValueError("missing or extra results")
    errors, incorrect, style = [], [], []
    for k, value in outcomes.items():
        try:
            if not isinstance(value, str):
                errors.append(k)
                continue
            tokens = words(value)
            if parse(tokens) != targets[k]:
                incorrect.append(k)
            if "1" in tokens or "+-" in "".join(tokens):
                style.append(k)
        except ValueError:
            errors.append(k)
    return {"unsupported": errors, "wrong": incorrect, "style": style}


def generate():
    from sympy import MatrixSymbol, latex, pretty

    a, b, c, d, e, f = (MatrixSymbol(name, 3, 3) for name in "ABCDEF")
    outputs = {
        "str": str,
        "ascii": lambda x: pretty(x, use_unicode=False, wrap_line=False),
        "unicode": lambda x: pretty(x, use_unicode=True, wrap_line=False),
        "latex": latex,
    }
    for i, x in enumerate([a, a * b, a * b * c, a - b, a * (b + c), (a - b) * c]):
        for scale in SCALES:
            y = scale * x
            for j, z in enumerate([y, y + d, y - d, d - e * f + y]):
                for name, formatter in outputs.items():
                    try:
                        result = formatter(z)
                    except Exception as exc:  # noqa: BLE001 - retain each formatter's failure
                        result = {"exception": type(exc).__name__}
                    yield f"{i}/{scale}/{j}/{name}", result


if __name__ == "__main__":
    _, case, source, deps = sys.argv
    if case != "14248":
        raise ValueError("wrong case")
    sys.path[:0] = [source, deps]
    print(json.dumps(dict(generate()), sort_keys=True))
