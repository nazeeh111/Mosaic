"""Rank one-edit interventions by measured changes in distance to the goal."""

from __future__ import annotations

from fractions import Fraction

LIMIT = 10_000


def vector(hints, names, checks):
    """Only use a complete bounded vector. The Boolean verdict is independent."""
    if (
        not isinstance(hints, dict)
        or hints.keys() != set(names)
        or any(type(n) is not int or not 0 <= n <= LIMIT for n in hints.values())
    ):
        return None
    return [0 if checks[name] else hints[name] for name in names]


def propose(space, rows, distances, seen):
    """Transfer observed improvements, capped by the anchor's remaining shortfall."""
    if len(distances) < 2 or len(space.items) > 128:
        return None
    order = sorted(
        distances,
        key=lambda m: (-rows[m].bit_count(), sum(distances[m]), m.bit_count(), m),
    )
    # Bound the number and width of paired comparisons. Never drop a
    # candidate from the ordinary search because a distance is unavailable.
    sample = order[:64]
    if len(distances[sample[0]]) > 512:
        return None
    pairs = {
        b: [(m, m | b) for m in sample if not m & b and m | b in distances] for b in space.items
    }
    if not any(pairs.values()):
        return None
    for anchor in sample[:16]:
        gap = distances[anchor]
        choices = {}
        for b, contrasts in pairs.items():
            candidate = anchor ^ b
            if candidate in seen or not space.valid(candidate):
                continue
            gain = damage = 0
            for left, right in contrasts:
                if b & anchor:
                    left, right = right, left
                for old, new, remaining in zip(distances[left], distances[right], gap, strict=True):
                    if old > new:
                        gain += min(remaining, old - new)
                    else:
                        damage += new - old
            choices[candidate] = (
                Fraction(gain - damage, gain + damage or 1),
                Fraction(gain - damage, len(contrasts) or 1),
                -candidate.bit_count(),
                -candidate,
                gain,
                damage,
                len(contrasts),
            )
        if choices:
            mask = max(choices, key=choices.get)
            *_, gain, damage, count = choices[mask]
            return mask, {
                "arm": "distance",
                "anchor": anchor,
                "gain": gain,
                "damage": damage,
                "comparisons": count,
            }
    return None
