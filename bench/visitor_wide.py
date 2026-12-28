"""Additional check after the spacing trial. Never use rendered values to compose the inputs."""

import json
import sys
from pathlib import Path

# Each key is an ordered product of distinct generators. The coefficients
# come from expanding the six fixture shapes outside the tested framework.
GROUPS = (
    {"AC": 1, "AD": -1, "BC": 1, "BD": -1},
    {"AC": 1, "AD": 1, "BC": -1, "BD": -1},
    {"ACD": 1, "ACE": -1, "BCD": 1, "BCE": -1},
    {"CA": 1, "CB": -1, "DA": -1, "DB": 1},
    {"ABDF": 1, "ABEF": -1, "ACDF": 1, "ACEF": -1},
    {"BD": 1, "BC": 1, "AD": -1, "AC": -1},
)
FORMATS = ("str", "ascii", "unicode", "latex")


def expected():
    for i, terms in enumerate(GROUPS):
        for n in range(-7, 8):
            for j, (factor, extra) in enumerate(
                ((n, {"G": 1, "HI": -1}), (-n, {"GH": 1, "I": -1}))
            ):
                answer = {**{k: factor * v for k, v in terms.items() if factor}, **extra}
                for name in FORMATS:
                    yield f"{i}/{n}/{j}/{name}", answer


def score(data):
    from bench.visitor_grid import parse, words

    wanted = dict(expected())
    if set(data) != (set(wanted) | {f"element/{i}/{p}" for i in range(6) for p in FORMATS}):
        raise ValueError("wrong challenge population")
    wrong, errors, style = [], [], []
    for key, v in data.items():
        if not isinstance(v, str):
            errors.append(key)
            continue
        if key.startswith("element/"):
            continue
        try:
            tokens = words(v)
            if parse(tokens) != wanted[key]:
                wrong.append(key)
            if "1" in tokens or "+-" in "".join(tokens):
                style.append(key)
        except ValueError:
            errors.append(key)
    return {"unsupported": errors, "wrong": wrong, "style": style}


def run():
    from sympy import MatrixSymbol, latex, pretty

    a, b, c, d, e, f, g, h, i, z = (MatrixSymbol(x, 3, 3) for x in "ABCDEFGHIZ")
    renderers = {
        "str": str,
        "ascii": lambda x: pretty(x, use_unicode=False, wrap_line=False),
        "unicode": lambda x: pretty(x, use_unicode=True, wrap_line=False),
        "latex": latex,
    }
    result = {}

    def emit(key, expr):
        for name, render in renderers.items():
            try:
                result[f"{key}/{name}"] = render(expr)
            except Exception as exc:  # noqa: BLE001 - preserve failed renderings
                result[f"{key}/{name}"] = {"exception": type(exc).__name__}

    for k, x in enumerate(
        (
            (a + b) * (c - d),
            (a - b) * (c + d),
            (a + b) * c * (d - e),
            (c - d) * (a - b),
            a * (b + c) * (d - e) * f,
            (b - a) * (d + c),
        )
    ):
        for n in range(-7, 8):
            emit(f"{k}/{n}/0", n * x + g - h * i)
            emit(f"{k}/{n}/1", g * h - n * x - i)
    for k, x in enumerate((a, -a, a - b, a * b - b * c, a * (b - c), -(a - b) * (c + d))):
        emit(f"element/{k}", z[0, 0].subs(z, x))
    return result


if __name__ == "__main__":
    _, case, root, deps = sys.argv
    if case != "14248":
        raise ValueError("wrong issue")
    sys.path[:0] = [str(Path(root).resolve()), deps]
    print(json.dumps(run(), sort_keys=True))
