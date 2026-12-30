"""Use intervention evidence to propose experiments. Never infer a check result."""

from __future__ import annotations

from collections import Counter
from itertools import combinations

from .edits import bits


def _views(group, checks, rows, unknown):
    """Measured positive and negative answers for each choice, excluding deferred checks."""
    good, bad = {}, {}
    for mask, outcome in rows.items():
        choice = mask & group
        known = checks & ~unknown.get(mask, 0)
        good[choice] = good.get(choice, 0) | (known & outcome)
        bad[choice] = bad.get(choice, 0) | (known & ~outcome)
    disagreement = 0
    for choice, passes in good.items():
        disagreement |= passes & bad[choice]
    return good, bad, disagreement


def _infer(space, target, rows, unknown):
    groups = {}
    for group in sorted(set(space.paths.values()) - {0}):
        # Changes with the rest fixed support a hypothesis. Changes with
        # this file fixed falsify it. Neither permits skipping execution.
        _, _, contrary = _views(group, target, rows, unknown)
        _, _, effect = _views(space.full ^ group, target, rows, unknown)
        if related := effect & ~contrary:
            groups[group] = related
    return groups


def _trial(space, group, versions):
    # Count a local version once however often it occurs in the history.
    support = Counter(b for m in versions for b in bits(m))
    ordered = sorted(bits(group), key=lambda b: (-support[b], b))
    for bit in ordered:
        if bit not in versions:
            return bit
    for a, b in combinations(ordered[:32], 2):
        if not space.conflicts[a] & b and a | b not in versions:
            return a | b
    return None


def separate(space, names, rows, unknown, seen, isolated=None):
    """Try independent reductions together in a single fully tested program."""
    if not rows or len(space.paths) < 2 or len(rows) * len(space.paths) > 250_000:
        return None
    target = (1 << len(names)) - 1
    if isolated:
        groups = {}
        assigned = 0
        for i, name in enumerate(names):
            if name not in isolated:
                continue
            group = sum(space.paths[p] for p in isolated[name])
            if group not in groups and group & assigned:
                return None
            groups[group] = groups.get(group, 0) | 1 << i
            assigned |= group
    else:
        groups = _infer(space, target, rows, unknown)
    if len(groups) < 2 or len(groups) * len(rows) > 250_000:
        return None

    if not isolated:
        passed = 0
        for mask, score in rows.items():
            passed |= score & ~unknown.get(mask, 0)
        # A never-passing check has no positive witness. Explore remaining
        # files without claiming that any one of them controls this check.
        if passed != target:
            for group in sorted(set(space.paths.values()) - {0}):
                groups.setdefault(group, 0)

    candidate = 0
    anchors = []
    probes = []
    for group, required in groups.items():
        positive, negative, contrary = _views(group, required, rows, unknown)
        if contrary:
            return None
        best = min(
            positive,
            key=lambda m, good=positive, bad=negative: (
                -good[m].bit_count(),
                bad[m].bit_count(),
                m.bit_count(),
                m,
            ),
        )
        part = None
        if not required or positive[best] != required:
            part = _trial(space, group, positive)
        if part is None:
            candidate |= best
            anchors.append([required, best, positive[best]])
        else:
            candidate |= part
            probes.append(part)

    if isolated and not probes and all(wanted == hit for wanted, _, hit in anchors):
        return None  # Already handled by the exact join.
    if not probes and not any(hit for _, _, hit in anchors):
        return None
    if candidate in seen or not space.valid(candidate):
        return None
    return candidate, {
        "arm": "separate",
        "inferred": not isolated,
        "anchors": anchors,
        "probes": probes,
    }


def hypotheses(groups, names, rows, unknown, *, unique=False):
    positive = negative = 0
    target = (1 << len(names)) - 1
    for mask, outcome in rows.items():
        known = target & ~unknown.get(mask, 0)
        positive |= outcome & known
        negative |= ~outcome & known
    varying = positive & negative
    tables = {group: _views(group, varying, rows, unknown) for group in groups}
    possible = {group: varying & ~cell[2] for group, cell in tables.items()}
    if unique:
        # Prefer a single winning local version when the data permit it.
        # If none fits, retain the weaker single-file hypotheses.
        sole = {}
        supported = 0
        for group, (good, _, _) in tables.items():
            one = many = 0
            for passing in good.values():
                many |= one & passing
                one |= passing
            sole[group] = possible[group] & ~many
            supported |= sole[group]
        possible = {g: sole[g] | (v & ~supported) for g, v in possible.items()}
    once = twice = 0
    for tests in possible.values():
        twice |= once & tests
        once |= tests

    anchors = {}
    for group in groups:
        tests = possible[group] & ~twice
        if tests:
            choices = [m for m, value in tables[group][0].items() if value & tests == tests]
            if choices:
                anchors[group] = min(choices, key=lambda m: (m.bit_count(), m))
    return tables, possible, twice, anchors


def locate(space, names, rows, unknown, seen, *, questions=True):
    """Ask which file explains a new pass after a simultaneous experiment.

    A local explanation remains possible until the same file selection has
    opposite verdicts. Replay positive choices on half the possible files
    and negative choices on the others. Either verdict rules out one side
    under the one-file hypothesis. Interactions can invalidate all choices.
    Actual execution is still required for every acceptance.
    """
    groups = sorted(set(space.paths.values()) - {0})
    if len(groups) < 2 or not rows or len(groups) * (len(rows) + len(names)) > 250_000:
        return None
    tables, possible, twice, anchors = hypotheses(groups, names, rows, unknown)
    question = None
    for check in bits(twice if questions else 0):
        domain = [g for g in groups if possible[g] & check]
        if any(g not in anchors for g in domain) and (
            question is None or len(domain) < len(question[1])
        ):
            question = (check, domain)
    # Resolve one question first. Use any remaining unassigned files for
    # new experiments. Fall back to exploration on a duplicate replay.
    if question is not None:
        check, domain = question
        choices = dict(anchors)
        kept = sum(1 for g in domain if g in choices and tables[g][0][choices[g]] & check)
        for g in domain:
            if g in choices:
                continue
            keep = kept < (len(domain) + 1) // 2
            options = tables[g][0 if keep else 1]
            choices[g] = min(
                (m for m, value in options.items() if value & check),
                key=lambda m: (m.bit_count(), m),
            )
            kept += int(keep)
        proposal = _pack(space, groups, tables, possible, choices, seen)
        if proposal is not None:
            return proposal, {
                "arm": "locate",
                "check": names[check.bit_length() - 1],
                "alternatives": len(domain),
                "positive_choices": kept,
            }
    candidate = _pack(space, groups, tables, possible, anchors, seen)
    if candidate is not None:
        return candidate, {"arm": "locate", "fixed": len(anchors)}
    return None


def _pack(space, groups, tables, possible, choices, seen):
    mask = sum(choices.values())
    for g in groups:
        if g in choices:
            continue
        good = tables[g][0]
        part = _trial(space, g, good)
        if part is None:
            part = min(
                good,
                key=lambda m, table=good, tests=possible[g]: (
                    -(table[m] & tests).bit_count(),
                    m.bit_count(),
                    m,
                ),
            )
        mask |= part
    if mask in seen or not space.valid(mask):
        return None
    return mask
