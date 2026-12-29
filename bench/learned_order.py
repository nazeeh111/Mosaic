"""Count which side of a small edit earlier failed checks preferred."""

from __future__ import annotations

import re
from collections import Counter, defaultdict

from mosaic.workspace import digest


def sign(value):
    return int(value > 0) - int(value < 0)


def _shape(value):
    if value.isidentifier():
        return "id"
    if value.isdecimal():
        return "num"
    return value


def key(text, edit):
    """Describe a replacement and its context, treating reversals as the same choice."""
    before = text[edit.start : edit.end]
    after = edit.text
    if not (before and after and max(len(before), len(after)) <= 16):
        return None
    line = text.count("\n", 0, edit.start)
    prefix = text[text.rfind("\n", 0, edit.start) + 1 : edit.start]
    suffix = text[edit.end :].partition("\n")[0]
    left = re.findall(r"\w+|[^\s\w]", prefix)
    right = re.findall(r"\w+|[^\s\w]", suffix)
    a = _shape(left[-1]) if left else ""
    b = _shape(right[0]) if right else ""
    role = left[0] if left and left[0] in {"if", "else", "return", "elif", "for"} else "other"
    pair = sorted((before, after))
    direction = 1 if after == pair[0] else -1
    contexts = [(), ("left", a), ("right", b), ("both", a, b), ("role", role)]
    return [line, direction, [digest([pair, *ctx]) for ctx in contexts]]


def keys(space):
    return [key(space.base[e.path], e) for e in space.items.values()]


def effects(rows, bit, distances=None):
    gains = losses = better = worse = 0
    for mask, passed in rows.items():
        if mask & bit or mask | bit not in rows:
            continue
        new = rows[mask | bit]
        gains += (new & ~passed).bit_count()
        losses += (passed & ~new).bit_count()
        if distances is not None:
            for x, y in zip(distances[mask], distances[mask | bit], strict=True):
                better += x > y
                worse += x < y
    return (gains - losses) / max(gains + losses, 1), (better - worse) / max(better + worse, 1)


def fit(history, target, method="votes"):
    """A site casts at most one vote for each context despite repeated tasks."""
    seen = set()
    counts = defaultdict(Counter)
    for rec in history:
        source = rec["source"]
        rows = dict(rec["rows"])
        if source in seen or target in rows.values():
            continue
        seen.add(source)
        anchor = min(rows, key=lambda m: (-rows[m].bit_count(), m.bit_count(), m))
        for i, choice in enumerate(rec["keys"]):
            if choice is None:
                continue
            line, direction, contexts = choice
            bit = 1 << i
            vote = sign(effects(rows, bit)[0])
            if method == "frequency":
                vote = -1
            elif method == "best":
                vote = 1 if anchor & bit else -1
            if vote:
                for context in contexts:
                    counts[context][rec["name"], line] += direction * vote
    return {
        ctx: [sum(map(sign, sites.values())), sum(map(bool, sites.values()))]
        for ctx, sites in counts.items()
    }


def offsets(labels, book):
    weights = {}
    for i, label in enumerate(labels):
        scores = []
        if label and book:
            _, direction, contexts = label
            for context in contexts:
                margin, count = book.get(context, (0, 0))
                scores.append(direction * margin / (count + 2))
        weights[1 << i] = 2 * sum(scores) / max(1, len(scores))
    return weights


def propose(rows, distances, weights, *, local=False):
    """Order current programs and transfer agreement across their single-edit neighbors."""
    ranked = sorted(
        rows,
        key=lambda m: (
            -rows[m].bit_count(),
            sum(distances[m]) if distances else 0,
            m.bit_count(),
            m,
        ),
    )
    scores = {}
    for bit, prior in weights.items():
        p, q = effects(rows, bit, distances)
        off = on = 0
        for m, v in rows.items():
            if m & bit:
                on |= v
            else:
                off |= v
        a, b = (on & ~off).bit_count(), (off & ~on).bit_count()
        unique = (a - b) / max(1, a + b)
        scores[bit] = round(100_000 * (p + q + unique + (unique if local else prior)))
    top = sum(b for b, w in scores.items() if w > 0 or w == 0 and ranked[0] & b)
    if not local:
        if top not in rows:
            return top
        neighbors = {m ^ b for m in ranked[:5] for b in scores} - rows.keys()
        if neighbors:

            def value(m):
                total = sum(w for b, w in scores.items() if m & b)
                return total, -(m ^ ranked[0]).bit_count(), -m.bit_count(), -m

            return max(neighbors, key=value)
    for anchor in ranked[:16]:
        options = [anchor ^ b for b in scores if anchor ^ b not in rows]
        if options:

            def order(m, anchor=anchor):
                bit = m ^ anchor
                return scores[bit] if m & bit else -scores[bit], -m.bit_count(), -m

            return max(options, key=order)
    return None
