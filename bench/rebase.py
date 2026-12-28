"""Try a different common ancestor for each evidence-supported three-way merge."""

from __future__ import annotations

import itertools
import warnings
from collections import Counter
from functools import lru_cache

from mosaic.edits import Edit, edits
from mosaic.workspace import digest


def delta(before, after):
    return frozenset(e for p in before for e in edits(p, before[p], after[p]))


def apply(base, selected):
    result = base.copy()
    for change in sorted(selected, key=Edit.key, reverse=True):
        if change.file:
            result[change.path] = change.text
        else:
            text = result[change.path]
            result[change.path] = text[: change.start] + change.text + text[change.end :]
    return result


def choices(left, right):
    """All compatible edits, then a one-change transfer in either direction."""
    if len(left) + len(right) > 128:
        return
    for src, dst in ((left, right), (right, left)):
        usable = [e for e in src - dst if not any(e.collides(other) for other in dst)]
        if usable:
            yield dst.union(usable), len(usable)
        if len(usable) > 1:
            for e in sorted(usable, key=Edit.key):
                yield dst | {e}, 1


def parses(tree):
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            for name, text in tree.items():
                if text is not None and name.endswith(".py"):
                    compile(text, name, "exec", dont_inherit=True)
    except (SyntaxError, RecursionError, ValueError, OverflowError):
        return False
    return True


def proposals(trees, passed, base, *, alternate=True, limit=8):
    """Nominate unseen trees from the initial measurements only.

    'ori' is the common ancestor, 'b' and 'c' the two endpoints.
    Hashes identify contents, never the model that generated a tree.
    """
    observed = sorted(k for k, outcome in passed.items() if outcome is not None)
    if len(observed) > 32:
        raise ValueError("limit analysis to 32 measured inputs")

    @lru_cache(maxsize=1024)
    def changes(ori, other):
        return delta(trees[ori], trees[other])

    origins = observed if alternate else [base]
    ranks = {}
    evidence = {}
    support = Counter()
    for b, c in itertools.combinations(observed, 2):
        union = passed[b] | passed[c]
        mutual = min((passed[b] & ~passed[c]).bit_count(), (passed[c] & ~passed[b]).bit_count())
        for ori in origins:
            if ori in (b, c):
                continue
            # Prefer a pivot where both contributions are gains over the
            # pivot, with few regressions and small source transitions.
            losses = (passed[ori] & ~(passed[b] & passed[c])).bit_count()
            independent = (union & ~passed[ori] & ~(passed[b] & passed[c])).bit_count()
            left, right = changes(ori, b), changes(ori, c)
            unique = set()
            for selected, size in choices(left, right):
                if selected in unique:
                    continue
                unique.add(selected)
                value = apply(trees[ori], selected)
                key = digest(value)
                if key in trees:
                    continue
                rank = (-union.bit_count(), -mutual, losses, -independent, len(left | right), -size)
                support[key] += 1
                if key not in ranks or rank < ranks[key]:
                    ranks[key] = rank
                    evidence[key] = (ori, b, c, selected)
    count = 0
    for key in sorted(ranks, key=lambda k: (*ranks[k], -support[k], k)):
        ori, b, c, selected = evidence[key]
        value = apply(trees[ori], selected)
        if parses(value):
            yield (
                value,
                {
                    "ancestor": ori,
                    "ends": [b, c],
                    "rank": list(ranks[key]),
                    "support": support[key],
                },
            )
            count += 1
            if count >= limit:
                break
