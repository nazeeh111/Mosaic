"""Reconstruct seven frozen relation patches with fixed text templates and 30 raw archives."""

from __future__ import annotations

import argparse
from pathlib import Path

from .rebuild_promotion import EQUALITY, PUBLIC, TYPES, rebuild, witnesses
from .verify_fresh import RESULTS, read_gz
from .verify_recovery import export, identity, require, sha

CORE = "sympy/core/relational.py"
SEARCH = RESULTS / "relation-search.json.gz"
CANDIDATES = [
    "local",
    "converted",
    "general",
    "single",
    "boolean",
    "without-strict",
    "without-guard",
]


def insert(source, anchor, text):
    require(source.count(anchor) == 1, "ambiguous text")
    return source.replace(anchor, text + anchor)


def reconstruct(tree, name):
    """Use text positions and known formulas, independently of AST synthesis or test selection."""
    result = tree.copy()
    if name != "without-guard":
        code = result[CORE].splitlines(keepends=True)
        code.insert(
            558,
            b"""        from sympy.sets.sets import Set
        if isinstance(self.lhs, Set) and isinstance(self.rhs, Set):
            return self
""",
        )
        result[CORE] = b"".join(code)
    if name != "without-strict":
        first, second = "self.is_subset(other)", "other.is_subset(self)"
        for method, a, b in (("is_subset", first, second), ("is_superset", second, first)):
            condition = f"fuzzy_and(({a}, fuzzy_not({b})))"
            if name == "boolean":
                condition = f"({a} and (not {b}))"
            block = (
                "            if isinstance(self, ProductSet) or isinstance(other, ProductSet):\n"
                f"                return {condition}\n"
            )
            result[TYPES] = insert(
                result[TYPES],
                f"            return self != other and self.{method}(other)\n".encode(),
                block.encode(),
            )
    before = result[EQUALITY]
    suffix = b"    return None\n"
    require(before.endswith(suffix), "missing dispatch")
    equality = b"return tfn[fuzzy_and((lhs.is_subset(rhs), rhs.is_subset(lhs)))]\n"
    if name == "boolean":
        equality = b"return tfn[(lhs.is_subset(rhs) and rhs.is_subset(lhs))]\n"
    if name == "general":
        result[EQUALITY] = before.removesuffix(suffix) + b"    " + equality
    else:
        guard = b"    if isinstance(lhs, ProductSet) or isinstance(rhs, ProductSet):\n"
        if name == "converted":
            guard += b"""        a = lhs.rewrite(FiniteSet) if isinstance(lhs, ProductSet) else lhs
        b = rhs.rewrite(FiniteSet) if isinstance(rhs, ProductSet) else rhs
        if not isinstance(a, ProductSet) and not isinstance(b, ProductSet):
            known = _eval_is_eq(a, b)
            if known is not None:
                return known
"""
        result[EQUALITY] = before.removesuffix(suffix) + guard + b"        " + equality + suffix
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    old = read_gz(PUBLIC)
    choices = read_gz(SEARCH)
    base, workers, roster = witnesses(args.data)
    require(roster == read_gz(RESULTS / "promotion-roster.json.gz")["roster"], "archive mismatch")
    previous = rebuild(base, workers, old["plan"])
    print(
        len(roster),
        "archives,",
        sum("tree" in r for r in roster.values()),
        "comparable",
        flush=True,
    )
    for name in CANDIDATES:
        starting = old["plan"]["proposals"]["single" if name == "single" else "override"]
        tree = reconstruct(previous[starting], name)
        key = identity(tree)
        delta = export(base, tree)
        require(
            key == choices["plan"]["trees"][name]
            and sha(delta) == choices["results"][name]["patch"],
            "wrong reconstruction: " + name,
        )
        print(name, key, sum(r.get("tree") == key for r in roster.values()), "matches", flush=True)
        if args.out:
            args.out.mkdir(parents=True, exist_ok=True)
            with (args.out / (name + ".patch")).open("xb") as f:
                f.write(delta)


if __name__ == "__main__":
    main()
