"""Choose experiments from positions that changed in one failed equality."""

from __future__ import annotations

from collections import defaultdict

from .distance import propose
from .interactions import Experiment


def aligned(rows, unknown, hints, target, names):
    """Use a single shared failing check, call site and ordered output shape."""
    missing = target ^ rows[0]
    if missing.bit_count() != 1 or 0 not in hints:
        return {}
    check, site, base = hints[0]
    if check != names[missing.bit_length() - 1]:
        return {}
    return {
        m: changes
        for m, (name, key, changes) in hints.items()
        if rows.get(m) == rows[0]
        and not unknown.get(m)
        and name == check
        and key == site
        and len(changes) == len(base)
    }


def step(axes, table):
    """Split all groups with both gains and losses in one execution.

    A column identifies edits that have always moved together. If a
    position agrees with exactly that column of changes from the anchor,
    it could depend on one of those edits. Keep the entire group for
    improvements alone. One changed position without a matching column
    refutes this model. Ordinary search can still propose any program.
    """
    sample = tuple(table)
    classes = defaultdict(list)
    for axis in axes:
        column = tuple(bool(delta & axis) for delta in sample)
        if not any(column):
            return None
        classes[column].append(axis)
    gains, losses = set(), set()
    for pos, old in enumerate(table[0]):
        column = tuple(table[m][pos] != old for m in sample)
        if not any(column):
            continue
        if column not in classes:
            return None
        (gains if old == "1" else losses).add(column)
    if not gains:
        return None
    keep, split, trial = 0, [], 0
    for column, group in classes.items():
        if column in gains and column not in losses:
            keep |= sum(group)
        elif column in gains and len(group) > 1:
            split.append(sum(group))
            trial |= sum(group[::2])
    return keep | trial, {"keep": keep, "split": split}


def experiments(space, rows, unknown, hints, seen, target, names):
    """Use positional differences for proposals. Always require a real pass."""
    if len(hints) > 256 or len(aligned(rows, unknown, hints, target, names)) < 2:
        return
    plan = Experiment.plan(space)
    if not plan:
        return
    origin, axes = plan.origin, plan.axes
    full = sum(axes)
    # The independent model needs at most seven splits and one assembly.
    # With overlapping effects use the remaining trials for paired changes.
    for _ in range(8):
        records = aligned(rows, unknown, hints, target, names)
        table = {}
        for mask, vector in records.items():
            delta = mask ^ origin
            if not delta & ~full and all(delta & a in (0, a) for a in axes):
                table[delta] = flags(vector)
        split = step(axes, table) if 0 in table else None
        candidate = origin ^ split[0] if split else None
        if split and candidate not in seen and space.valid(candidate) and space.parses(candidate):
            details = {"arm": "compare", "origin": origin, **split[1]}
        else:
            if len({tuple(v) for v in records.values()}) < 2:
                return
            matches = {
                m: sum((not v) << i for i, v in enumerate(vec)) for m, vec in records.items()
            }
            near = propose(space, matches, records, seen)
            if not near or not space.parses(near[0]):
                return
            candidate, details = near
            details["arm"] = "compare-pair"
        yield candidate, {"check": hints[0][0], "positions": len(hints[0][2]), **details}
        if candidate not in aligned(rows, unknown, hints, target, names):
            return


def flags(vector):
    return "".join("1" if value else "0" for value in vector)


def closest(rows, unknown, hints, target, names):
    """Break an exact verdict tie only if every earlier match was preserved."""
    records = {m: flags(v) for m, v in aligned(rows, unknown, hints, target, names).items()}
    if not records:
        return None
    base = records[0]
    options = [
        m
        for m, positions in records.items()
        if positions != base and not int(positions, 2) & ~int(base, 2)
    ]
    if not options:
        return None
    best = min(options, key=lambda m: (records[m].count("1"), m.bit_count(), m))
    found = records[best]
    return best, {
        "check": hints[0][0],
        "positions": len(found),
        "base_differences": base.count("1"),
        "different_positions": [i + 1 for i, value in enumerate(found) if value == "1"],
    }
