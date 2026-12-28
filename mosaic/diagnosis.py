"""Signed local explanations and bounded, auditable residuals."""

from __future__ import annotations

from dataclasses import dataclass

from .edits import bits


def minimal(edges):
    """Remove redundant supersets from a family of bit sets."""
    kept = []
    for value in sorted(set(edges), key=lambda v: (v.bit_count(), v)):
        if not any(k & value == k for k in kept):
            kept.append(value)
    return kept


def transversals(edges, limit=32, work=4096):
    """Small inclusion-minimal hitting sets. Return completeness separately.

    A failed row must differ on at least one selected literal. The frontier
    consists of consistent explanations for every row processed so far.
    Truncation loses recall, never permits an inconsistent explanation.
    """
    groups = minimal(edges)
    if 0 in groups:
        return [], True
    front, complete = [0], True
    for edge in groups:
        pool = set()
        for value in front:
            if value & edge:
                pool.add(value)
            else:
                for bit in bits(edge):
                    pool.add(value | bit)
                    if len(pool) >= work:
                        complete = False
                        break
            if len(pool) >= work:
                complete = False
                break
        front = minimal(pool)
        if len(front) > limit:
            complete = False
            front = front[:limit]
    # After a width cut, a retained cover can still be reduced.
    if not complete:
        reduced = []
        for hit in front:
            for bit in bits(hit):
                if all((hit ^ bit) & group for group in groups):
                    hit ^= bit
            reduced.append(hit)
        front = minimal(reduced)
    return front, complete


@dataclass(frozen=True)
class Rule:
    present: int
    absent: int

    def matches(self, mask):
        return self.present & mask == self.present and not self.absent & mask


def explain(rows: dict[int, int], obligation: int, width=12):
    """For a passing tree p, hit every p XOR f for counterexamples f.

    The sign of each literal comes from p. Even *absence* can predict
    success, e.g. when a donor solves one check while breaking another.
    """
    good = [m for m, out in rows.items() if out & obligation]
    bad = [m for m, out in rows.items() if not out & obligation]
    if not bad:
        return [Rule(0, 0)] if good else []
    votes = {}
    for p in sorted(good, key=lambda v: (v.bit_count(), v))[:16]:
        covers, _ = transversals((p ^ f for f in bad), width, 256)
        for cover in covers:
            rule = Rule(cover & p, cover & ~p)
            if rule not in votes:
                votes[rule] = sum(rule.matches(m) for m in good)
    return sorted(
        votes,
        key=lambda r: (
            (r.present | r.absent).bit_count(),
            -votes[r],
            r.present.bit_count(),
            r.present,
            r.absent,
        ),
    )[:width]


def labels(mask, names):
    return [name for i, name in enumerate(names) if mask & (1 << i)]


def nearest(rows):
    return min(rows, key=lambda m: (-rows[m].bit_count(), m.bit_count(), m))


def _conflict(misses, compact):
    """Choose one smallest explanation. Keep the full frontier for search rules."""
    if not compact:
        covers, complete = transversals(misses, limit=256)
        return covers[0], complete
    # A single never-passed check is already optimal, even on a wide table.
    common = misses[0]
    for edge in misses[1:]:
        common &= edge
    if common:
        return common & -common, True

    # Partition checks by the rows they refute. One representative suffices
    # for every group. Superset failure rows impose no extra constraint.
    groups = []
    used = 0
    lower = 0
    edges = minimal(misses)
    for edge in edges:
        fresh = edge
        parts = []
        for group in groups:
            shared = group & edge
            if shared:
                parts.append(shared)
                fresh ^= shared
            if rest := group & ~edge:
                parts.append(rest)
        if fresh:
            parts.append(fresh)
        groups = parts
        if not edge & used:
            used |= edge
            lower += 1
    allowed = sum(group & -group for group in groups)
    covers, complete = transversals((edge & allowed for edge in edges), limit=256)
    core = covers[0]
    # Each disjoint failure row needs a separate check. With no common
    # failure, any valid conflict already needs at least two checks.
    return core, complete or core.bit_count() == max(lower, 2)


def next_check(rows, unknown, mask, reason, names):
    """Choose one deferred check. None requests every remaining check."""
    missing = unknown[mask]
    if missing.bit_count() == 1:
        return None
    if reason == "witness":
        # If even the worst completion beats all optimistic competitors,
        # this is the final witness. All its tests are required anyway.
        worst = {**rows, mask: rows[mask] & ~missing}
        if nearest(worst) == mask:
            return None
    else:
        target = (1 << len(names)) - 1
        core, _ = _conflict([target ^ (v & ~unknown.get(m, 0)) for m, v in rows.items()], True)
        missing &= core

    def risk(bit):
        # An optimistic zero is an observed failure. Unmeasured entries
        # contribute to neither side of the smoothed failure fraction.
        failures = sum(not v & bit for v in rows.values())
        known = len(rows) - sum(bool(u & bit) for u in unknown.values())
        return (failures + 1) / (known + 2)

    bit = max(bits(missing), key=risk)
    return names[bit.bit_length() - 1]


def refine(rows, unknown, names, exhaustive, *, compact=True, match=True):
    """Prove a nearest tree and an incompatible set from partial measurements.

    Rows give optimistic pass sets. The least conflict size on known passes
    bounds the true minimum from below. A conflict on optimistic passes gives
    an upper bound. They need not be the same conflict to prove equality.
    """
    if not rows:
        return None, None
    best = nearest(rows)
    if best in unknown:
        return None, (best, "witness")
    target = (1 << len(names)) - 1
    if rows[best] == target:
        return None, None
    known = {m: r & ~unknown.get(m, 0) for m, r in rows.items()} if unknown else rows
    core, complete = _conflict([target ^ v for v in known.values()], compact)
    opportunities = {m: rows[m] for m in unknown if rows[m] & core == core}
    if opportunities:
        if match and complete:
            other, _ = _conflict([target ^ v for v in rows.values()], compact)
            if other.bit_count() == core.bit_count():
                # Every smaller set fits at least one lower row. In particular,
                # each deletion of the alternate core has a measured witness.
                core = other
            else:
                return None, (nearest(opportunities), "core")
        else:
            return None, (nearest(opportunities), "core")
    return {
        "scope": "enumerated" if exhaustive else "observed",
        "witness": best,
        "missing": labels(target ^ rows[best], names),
        "preserve": labels(rows[best], names),
        "incompatible": labels(core, names),
        "core_minimum_cardinality": complete,
        "drop_witnesses": {
            names[b.bit_length() - 1]: next(
                m for m, v in known.items() if v & (core ^ b) == core ^ b
            )
            for b in bits(core)
        },
    }, None


def diagnose(rows, names, exhaustive):
    """A nearest tree and a separate set of jointly incompatible checks."""
    return refine(rows, {}, names, exhaustive)[0]
