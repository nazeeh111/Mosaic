"""Parameter substitution on the historical ConditionSet implementation."""

import json


def probe():
    from sympy import (
        ConditionSet,
        Contains,
        Interval,
        Lambda,
        Rational,
        S,
        Symbol,
        asin,
        imageset,
        pi,
    )

    x, y, n = map(Symbol, ("x", "y", "n"))
    one_third = Rational(1, 3)
    family = imageset(Lambda(n, 2 * n * pi + asin(y)), S.Integers)
    constrained = ConditionSet(x, Contains(y, Interval(-1, 1)), family)
    valid = Symbol("p", positive=True)
    pending = Symbol("z")
    short = Interval(-3, 2)
    only_positive = ConditionSet(x, y > 0, short)
    return {
        "image": constrained.subs(y, one_third) == family.subs(y, one_third),
        "outside": constrained.subs(y, 2) == S.EmptySet,
        "positive": only_positive.subs(y, valid) == short,
        "pending": only_positive.subs(y, pending) == ConditionSet(x, pending > 0, short),
    }


if __name__ == "__main__":
    print(json.dumps(probe()))
