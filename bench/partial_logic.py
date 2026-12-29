"""Synthesize two-input operations while preserving unknown observations."""

from __future__ import annotations

from functools import lru_cache
from itertools import product

VALUES = (False, True, None)
PAIRS = tuple(product(VALUES, repeat=2))
COMPLETE = tuple(product(VALUES[:2], repeat=2))


def _negate(x):
    return None if x is None else not x


def _both(a, b):
    if a is False or b is False:
        return False
    return None if a is None or b is None else True


def _either(a, b):
    return _negate(_both(_negate(a), _negate(b)))


def extend(table):
    """An incomplete input gets a label only if all completions agree."""
    if set(table) != set(COMPLETE) or not all(type(x) is bool for x in table.values()):
        raise ValueError("incomplete truth table")
    signature = []
    for x, y in PAIRS:
        outcomes = {
            v for (a, b), v in table.items() if (x is None or x == a) and (y is None or y == b)
        }
        signature.append(next(iter(outcomes)) if len(outcomes) == 1 else None)
    return tuple(signature)


@lru_cache(maxsize=1)
def vocabulary():
    """Keep one shortest expression per nine-row signature, up to nine nodes."""
    found = {}
    by_size = [[], []]

    def save(size, signature, code):
        if signature not in found:
            found[signature] = (size, code)
            by_size[size].append((signature, code))

    for i, name in enumerate(("a", "b")):
        save(1, tuple(p[i] for p in PAIRS), (name,))
    for v in (False, True):
        save(1, (v,) * len(PAIRS), (str(v),))
    for size in range(2, 10):
        by_size.append([])
        for sig, term in by_size[size - 1]:
            save(size, tuple(map(_negate, sig)), ("not", term))
        for left in range(1, (size - 1) // 2 + 1):
            right = size - 1 - left
            for (a, x), (b, y) in product(by_size[left], by_size[right]):
                for name, op in (("and", _both), ("or", _either)):
                    save(size, tuple(map(op, a, b)), (name, x, y))
    return found


def learn(rows):
    """Rows are (input pair, output tuple, witness ID), in increasing cost order."""
    table = {}
    witness = {}
    arity = None
    for args, outputs, key in rows:
        if len(args) != 2 or not outputs or not all(type(v) is bool for v in (*args, *outputs)):
            raise ValueError("expected complete Boolean observations")
        if arity is None:
            arity = len(outputs)
        if arity != len(outputs):
            raise ValueError("inconsistent output width")
        if args in table and table[args] != outputs:
            return {"status": "conflict", "examples": [witness[args], key]}
        table[args] = outputs
        witness.setdefault(args, key)
    missing = [list(p) for p in COMPLETE if p not in table]
    if missing:
        return {"status": "missing", "inputs": missing}
    library = vocabulary()
    expressions = []
    for i in range(arity):
        signature = extend({k: v[i] for k, v in table.items()})
        if signature not in library:
            return {"status": "outside_grammar"}
        size, term = library[signature]
        expressions.append({"nodes": size, "term": term, "values": signature})
    return {
        "status": "complete",
        "examples": [witness[k] for k in COMPLETE],
        "expressions": expressions,
    }


def emit(node, a, b, *, boolean=False):
    """Print a term with either three-valued primitives or ordinary Python logic."""
    root, *args = node
    if not args:
        return {"a": a, "b": b, "True": "True", "False": "False"}[root]
    terms = [emit(child, a, b, boolean=boolean) for child in args]
    if root == "not":
        return f"(not {terms[0]})" if boolean else f"fuzzy_not({terms[0]})"
    x, y = terms
    return f"({x} {root} {y})" if boolean else f"fuzzy_{root}(({x}, {y}))"
