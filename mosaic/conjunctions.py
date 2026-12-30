"""Choose the next experiment when pairs alone cannot explain the evidence."""

from __future__ import annotations

import random
from functools import lru_cache
from itertools import combinations

from .edits import bits


@lru_cache(maxsize=4)
def rules(n):
    """Pack all signed conjunctions of one, two or three choices into bitsets.

    Each bit denotes a possible rule for one check. For each coordinate
    return the rules compatible with that coordinate set to zero or one.
    """
    if not 3 <= n <= 32:
        raise ValueError("expected 3 to 32 choices")
    positive, negative = [0] * n, [0] * n
    offset = 0
    for size in range(1, 4):
        width = 1 << size
        block = (1 << width) - 1
        patterns = [sum(1 << s for s in range(width) if s & (1 << j)) for j in range(size)]
        for group in combinations(range(n), size):
            for i, pattern in zip(group, patterns, strict=True):
                positive[i] |= pattern << offset
                negative[i] |= (block ^ pattern) << offset
            offset += width
    universe = (1 << offset) - 1
    return tuple((universe ^ p, universe ^ q) for p, q in zip(positive, negative, strict=True))


def matches(options, mask):
    """All rules predicting a pass on this program."""
    value = options[0][mask & 1]
    for i in range(1, len(options)):
        value &= options[i][(mask >> i) & 1]
    return value


def propagate(options, families):
    """A shared solution must respect each unanimous requirement.

    If all explanations of one check require a choice, discard explanations
    for other checks that forbid it. Stop on conflict or at a fixed point.
    """
    positive = negative = 0
    while families and 0 not in families:
        keep = -1
        changed = False
        for i, (zero, one) in enumerate(options):
            if (positive | negative) & (1 << i):
                continue
            if any(not h & zero for h in families):
                positive |= 1 << i
                keep &= one
                changed = True
            if any(not h & one for h in families):
                negative |= 1 << i
                keep &= zero
                changed = True
        if positive & negative:
            break
        if not changed:
            return positive, negative, families
        families = {h & keep for h in families}
    return None


def split(axes, rows, target, trials):
    """Prefer a program that separates many still viable explanations."""
    n = len(axes)
    if n > 32 or n < 3 or len(rows) > 96 or target.bit_length() > 128:
        return None
    options = rules(n)

    # A group can swap several mutually exclusive edits together.
    def compressed(mask):
        return sum(1 << i for i, g in enumerate(axes) if g & mask)

    observations = {compressed(m): score for m, score in rows.items()}
    families = {target: options[0][0] | options[0][1]}
    for mask, verdict in observations.items():
        passed = matches(options, mask)
        updated = {}
        for checks, hypotheses in families.items():
            if checks & verdict:
                updated[checks & verdict] = hypotheses & passed
            if checks & ~verdict:
                updated[checks & ~verdict] = hypotheses & ~passed
        families = updated
    # Ignore constant passes and checks already outside the rule class.
    # They still must pass the real test, including on the final candidate.
    constant = target
    for verdict in observations.values():
        constant &= verdict
    hypotheses = {h for checks, h in families.items() if h and not checks & constant}
    result = propagate(options, hypotheses)
    if not result:
        return None
    yes, no, remaining = result
    counts = [(h, h.bit_count()) for h in remaining]

    def score(mask):
        # Equal weight per distinct hypothesis set. Two independent draws
        # disagree with probability 2p(1-p). Rank with integer arithmetic.
        predicted = matches(options, mask)
        split_score = support = 0
        for h, size in counts:
            agree = (predicted & h).bit_count()
            split_score += (1 << 24) * agree * (size - agree) // (size * size)
            support += (1 << 16) * agree // size
        return split_score, support, -mask.bit_count(), -mask

    rng = random.Random(len(rows))
    candidates = {0, *(compressed(m) for m in trials)}
    candidates.update(rng.getrandbits(n) for _ in range(64))
    pool = {(m & ~no) | yes for m in candidates} - observations.keys()
    if not pool:
        return None
    chosen = max(pool, key=score)

    def unpack(m):
        return sum(axes[b.bit_length() - 1] for b in bits(m))

    return unpack(chosen), {
        "arm": "discriminate",
        "families": len(remaining),
        "alternatives": sum(v for _, v in counts),
        "included": unpack(yes),
        "excluded": unpack(no),
    }
