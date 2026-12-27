"""Additional behaviors after the eight-issue search. Requires only the target package."""

import itertools
import json
import sys
from pathlib import Path


def parse_tags():
    import django
    from django.conf import settings
    from django.template import TemplateSyntaxError
    from django.template.base import Parser
    from django.template.library import parse_bits

    settings.configure(SECRET_KEY="fixture", USE_TZ=False, USE_L10N=False, INSTALLED_APPS=[])
    django.setup()
    parser = Parser([])
    options = ["'item'", "x=one", "k=two", "extra=3", "y=4"]
    for with_context, variadic, capture, required in itertools.product((False, True), repeat=4):
        params = ["x"] if not with_context else ["context", "x"]
        kw = ["k", "y"]
        defaults = {"y": 1}
        if not required:
            defaults["k"] = 2
        for count in range(4):
            for tokens in itertools.product(options, repeat=count):
                kind = "regular" if not with_context else "context"
                if len(tokens) != len(set(tokens)):
                    kind = "repeated"
                try:
                    args, kwargs = parse_bits(
                        parser,
                        list(tokens),
                        params,
                        "args" if variadic else None,
                        "kwargs" if capture else None,
                        None,
                        kw,
                        defaults,
                        with_context,
                        "show",
                    )
                    yield [
                        kind,
                        "bound",
                        list(map(str, args)),
                        {k: str(v) for k, v in kwargs.items()},
                    ]
                except TemplateSyntaxError as exc:
                    yield [kind, "rejected", str(exc)]


def extrema():
    from sympy import I, Max, Min, Rational, Symbol, oo, srepr

    class SubMin(Min):
        pass

    class SubMax(Max):
        pass

    x = Symbol("x", real=True)
    y = Symbol("y", nonnegative=True)
    factors = [-oo, -1, 0, Rational(1, 3), 3, oo, x, y]
    cases = [("empty", ()), ("imaginary", (I,)), ("mixed", (x, x, 2, -oo))]
    cases += [("one", (a,)) for a in factors]
    cases += [("pair", pair) for pair in itertools.product(factors, repeat=2)]
    for fn in [Min, Max, SubMin, SubMax]:
        for opts in [{}, {"evaluate": False}, {"evaluate": True}]:
            for kind, args in cases:
                try:
                    value = fn(*args, **opts)
                    yield [kind, "returned", str(value), srepr(value), value is fn.identity]
                except (ValueError, TypeError) as exc:
                    yield [kind, "rejected", type(exc).__name__]
            for a in factors:
                try:
                    yield ["nested", "returned", srepr(fn(a, fn(**opts), **opts))]
                except (ValueError, TypeError) as exc:
                    yield ["nested", "rejected", type(exc).__name__]


if __name__ == "__main__":
    case, repo, deps = sys.argv[1:]
    sys.path[:0] = [str(Path(repo).resolve()), str(Path(deps).resolve())]
    tests = {"12262": parse_tags, "15809": extrema}
    print(json.dumps(list(tests[case]()), sort_keys=True))
