"""Join passing observations on common editable paths. Only execution can accept a join."""

from __future__ import annotations

from .edits import bits
from .workspace import digest

WIDTH = 128


def consistent(answers, scopes, tree, checks):
    """One deterministic answer per command and per actual isolated input."""
    for name in scopes.keys() & checks.keys():
        key = name, digest({p: tree[p] for p in scopes[name]})
        if answers.setdefault(key, checks[name]) is not checks[name]:
            return False
    return True


def _rank(mask):
    return mask.bit_count(), mask


def join(space, names, isolated, rows, unknown, seen):
    """Bounded natural join of measured projections, with exact agreement on overlaps.

    A rule covers a set of files, including the choice to leave one unchanged.
    Group commands on the same files. Deferred answers cannot supply a witness.
    The width limit may lose proposals. It never supplies an exhaustion proof.
    """
    columns = {}
    for index, name in enumerate(names):
        if name in isolated:
            paths = sum(space.paths[p] for p in isolated[name])
            columns[paths] = columns.get(paths, 0) | (1 << index)
    if len(columns) < 2:
        return
    relations = {}
    for paths, required in columns.items():
        good, bad = {}, set()
        for mask, outcome in rows.items():
            key = mask & paths
            missing = unknown.get(mask, 0)
            if required & ~(outcome | missing):
                bad.add(key)
            elif not required & missing:
                good.setdefault(key, mask)
        for key in bad:
            good.pop(key, None)
        if not good:
            return
        relations[paths] = good

    # Keep absences fixed as well as presences. OR alone can silently undo
    # a previous witness by adding an edit on a shared path.
    frontier = [0]
    covered = 0
    witnesses = {}
    while relations:
        group = min(
            relations,
            key=lambda g: (len(relations[g]), -(covered & g).bit_count(), g),
        )
        good = relations.pop(group)
        witnesses[group] = good
        common = covered & group
        index = {}
        for part in sorted(good, key=_rank)[:WIDTH]:
            index.setdefault(part & common, []).append(part)
        combinations = {left | part for left in frontier for part in index.get(left & common, ())}
        if not combinations:
            return
        frontier = sorted(combinations, key=_rank)[:WIDTH]
        covered |= group
    # Paths without local checks may supply glue. Prefer the base, followed
    # by observed choices with the most confirmed passes.
    ranked = sorted(rows, key=lambda m: (-(rows[m] & ~unknown.get(m, 0)).bit_count(), _rank(m)))
    tails = list(dict.fromkeys([0, *(m & ~covered for m in ranked)]))[:16]
    for tail in tails:
        for partial in frontier:
            candidate = partial | tail
            if candidate not in seen and space.valid(candidate):
                yield (
                    candidate,
                    {
                        "arm": "join",
                        "sources": [
                            {
                                "checks": [names[b.bit_length() - 1] for b in bits(columns[group])],
                                "mask": good[partial & group],
                            }
                            for group, good in witnesses.items()
                        ],
                        "other_edits": tail,
                    },
                )
