"""Choose one side of a Python function before executing the body.

A failed trace rules out every policy that would have made all the same
choices on that trace. For one-call tests a split can therefore be solved
independently on each side, without trying the Cartesian product.
"""

from __future__ import annotations

import itertools

from .call_facts import BASIC, RULES, expression


def conditions(columns, full, mode="double"):
    """Keep the simplest representative of each unordered observed split."""
    if mode not in ("basic", "single", "double"):
        raise ValueError("invalid guard mode")
    seen = {0, full}
    atoms = []
    for i, (key, region) in enumerate(columns):
        if region in seen or mode == "basic" and key[0] not in BASIC:
            continue
        seen.update((region, region ^ full))
        atoms.append(i)
        yield ((i, True),), region
    if mode == "double":
        combined = sorted(
            itertools.combinations(atoms, 2),
            key=lambda ab: sum(RULES[columns[i][0][0]][0] for i in ab),
        )
        for i, j in combined:
            for a, b in itertools.product((True, False), repeat=2):
                left = columns[i][1] ^ (0 if a else full)
                right = columns[j][1] ^ (0 if b else full)
                region = left & right
                if region not in seen:
                    seen.update((region, region ^ full))
                    yield ((i, a), (j, b)), region


def guard(columns, terms, params, prefix=""):
    parts = []
    for i, positive in terms:
        expr = expression(columns[i][0], params, prefix)
        if not positive:
            expr = "not (" + expr + ")"
        parts.append(expr)
    return parts[0] if len(parts) == 1 else " and ".join("(" + x + ")" for x in parts)


def rank(columns, terms, a, b, quality):
    """Prefer a short condition, then broad evidence and short implementations."""
    return (
        len(terms),
        sum(RULES[columns[i][0][0]][0] for i, _ in terms),
        *(x + y for x, y in zip(quality[a][:3], quality[b][:3], strict=True)),
        terms,
        quality[a][3],
        quality[b][3],
    )


def decide(columns, width, passed, quality, mode="double", *, other=None):
    """One invocation per example. Only a pass is usable, never an error or omission.

    Optionally require exactly one provider from each of two disjoint sets.
    The same guard vocabulary applies to both sets.
    """
    full = (1 << width) - 1
    groups = [sorted(passed, key=quality.get)]
    if other is not None:
        groups.append(sorted(other, key=quality.get))
        passed = {**passed, **other}

    def best(group, region):
        return next((i for i in group if not region & ~passed[i]), None)

    result = None
    for terms, region in conditions(columns, full, mode):
        if result and len(terms) > result[0][0]:
            break
        for left, right in zip(groups, reversed(groups), strict=True):
            a = best(left, region)
            b = best(right, full ^ region)
            if a is None or b is None or a == b:
                continue
            price = rank(columns, terms, a, b, quality)
            if not result or price < result[0]:
                result = price, (terms, a, b)
    return result[1] if result else None
