"""Use a single counterfactual program to separate several bundles of edits."""

from __future__ import annotations

from collections import defaultdict

from .edits import bits


def signatures(rows, unknown):
    """Group edits and checks by the same observed changes from the base.

    A column is a bit set of trials. Opposite requirements can share a
    column: the same edits always restored one check and broke another.
    This is evidence for choosing an experiment, never for accepting it.
    """
    edits = defaultdict(int)
    changes = defaultdict(int)
    baseline = rows[0]
    complete = (m for m in rows if m and not unknown.get(m))
    for i, mask in enumerate(complete):
        trial = 1 << i
        for b in bits(mask):
            edits[b] |= trial
        for t in bits(rows[mask] ^ baseline):
            changes[t] |= trial
    groups = defaultdict(int)
    checks = defaultdict(int)
    for b, column in edits.items():
        groups[column] |= b
    for t, column in changes.items():
        checks[column] |= t
    for column, tests in checks.items():
        if column in groups:
            yield groups[column], tests & ~baseline, tests & baseline


def intervene(space, names, rows, unknown, seen):
    """Keep useful bundles, drop harmful ones and bisect every mixed bundle at once."""
    if 0 not in rows or len(rows) * (len(names) + len(space.items)) > 1_000_000:
        return None
    keep = left = right = 0
    questions = []
    for group, gain, loss in signatures(rows, unknown):
        if gain and not loss:
            keep |= group
        elif gain and loss and group.bit_count() > 1:
            # Distinct columns give disjoint sets of edit coordinates.
            first = sum(list(bits(group))[::2])
            left |= first
            right |= group ^ first
            questions.append([group, gain, loss])
    if not keep and not questions:
        return None
    for part in dict.fromkeys((left, right)):
        proposal = keep | part
        for mask in dict.fromkeys((proposal, space.close(proposal))):
            if mask in seen or not space.valid(mask) or not space.parses(mask):
                continue
            return mask, {
                "arm": "intervene",
                "keep": keep,
                "questions": questions,
                "probe": part,
            }
    return None
