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


def contributors(sources):
    """Assign each recorded source edit to one run in a small covering set."""
    names = sorted({run for runs in sources.values() for run in runs})
    index = {run: 1 << i for i, run in enumerate(names)}
    choices = {edit: sum(index[run] for run in runs) for edit, runs in sources.items()}
    if not all(choices.values()):
        raise ValueError("missing edit source")
    cover, proved = _conflict(list(choices.values()), compact=True) if choices else (0, True)
    by_run = {}
    for edit, group in choices.items():
        first = next(bits(group & cover))
        by_run.setdefault(names[first.bit_length() - 1], []).append(edit)
    return {"by_run": by_run, "minimum_cardinality": proved}


def after_handoff(sources, starts, masks):
    """Subtract a known starting state before covering the selected edits.

    This measures the recorded derivation. Inputs without a captured
    start remain sources without any claim of independent invention.
    """
    inherited = {}
    unlocated = sorted(run for run, tree in starts.items() if tree not in masks)
    offered = {}
    for edit, runs in sources.items():
        donors = []
        for run in runs:
            if run in unlocated:
                continue
            if run in starts and masks[starts[run]] & int(edit):
                inherited.setdefault(run, []).append(edit)
            else:
                donors.append(run)
        offered[edit] = donors
    gaps = sorted(edit for edit, runs in offered.items() if not runs)
    return {
        "inherited": inherited,
        "unlocated_starts": unlocated,
        "unattributed": gaps,
        "cover": None if gaps or unlocated else contributors(offered),
    }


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


def _eligible(trace, valid):
    # A resolution supersedes the earlier partial observation of those bytes.
    latest = {r["tree"]: r for r in trace}
    return (r for r in latest.values() if r["passed"] is not None and valid(r["mask"]))


def examples(trace, names, task, valid):
    """Cover every demonstrated missing behavior with few recorded programs."""
    missing = set(task["missing"])
    wanted = sum(1 << i for i, name in enumerate(names) if name in missing)
    rows = sorted(
        _eligible(trace, valid),
        key=lambda r: (
            -r["passed"].bit_count(),
            (task["witness"] ^ r["mask"]).bit_count(),
            r["mask"],
        ),
    )
    # Transpose the evidence. Each behavior needs at least one of the
    # trees that actually passed it. Skipped checks supply no edges.
    providers = {}
    for i, row in enumerate(rows):
        for b in bits(row["passed"] & wanted):
            providers[b] = providers.get(b, 0) | (1 << i)
    if not providers:
        return {"by_tree": {}, "minimum_cardinality": True}
    cover, proved = _conflict(list(providers.values()), compact=True)
    by_tree = {}
    for b in bits(cover):
        row = rows[b.bit_length() - 1]
        by_tree[row["tree"]] = labels(wanted & row["passed"], names)
        wanted &= ~row["passed"]
    return {"by_tree": by_tree, "minimum_cardinality": proved}


def contrast(trace, names, task, valid, check=None):
    """Bound the cost of a missing behavior among admissible measured trees.

    Optimistically fill skipped checks to bound the loss from below.
    A measured gain with every skipped check counted as lost gives an
    upper bound and a concrete example. Neither step executes a proposal.
    """
    if check is None:
        check = next(n for n in task["missing"] if n in task["incompatible"])
    if check not in task["missing"]:
        raise ValueError("choose a missing check from next.json")
    focus = 1 << names.index(check)
    preserved = set(task["preserve"])
    keep = sum(1 << i for i, name in enumerate(names) if name in preserved)
    possible = []
    known = []
    for row in _eligible(trace, valid):
        passed = row["passed"]
        unknown = row.get("unknown", 0)
        if (passed | unknown) & focus:
            possible.append((keep & ~(passed | unknown)).bit_count())
        if passed & focus:
            known.append(row)

    def rank(row):
        return (
            (keep & ~row["passed"]).bit_count(),
            (keep & row.get("unknown", 0)).bit_count(),
            (task["witness"] ^ row["mask"]).bit_count(),
            row["mask"],
        )

    best = min(known, key=rank, default=None)
    example = None
    if best is not None:
        gain, unknown = best["passed"], best.get("unknown", 0)
        example = {
            "tree": best["tree"],
            "mask": best["mask"],
            "evidence": best["evidence"],
            "gains": labels(gain & ~keep, names),
            "losses": labels(keep & ~(gain | unknown), names),
            "unmeasured": labels(keep & unknown, names),
        }
    return {
        "check": check,
        "status": "observed" if known else "unmeasured" if possible else "not_observed",
        "lower": min(possible, default=None),
        "upper": rank(best)[0] if best is not None else None,
        "alternative": example,
    }


def isolate(trace, names, task, valid, check):
    """Find a short recorded change at minimum loss of preserved behavior.

    The starting program can move anywhere on the witness's exact verdict
    vector. Both endpoints need complete, admissible measurements. Distance
    is in recorded edit operations, including removals.
    """
    if check not in task["missing"]:
        raise ValueError("choose a missing check from next.json")
    focus = 1 << names.index(check)
    keep = sum(1 << names.index(name) for name in task["preserve"])
    before, after = [], []
    for row in _eligible(trace, valid):
        if row.get("unknown"):
            continue
        if row["passed"] == keep:
            before.append(row)
        elif row["passed"] & focus:
            after.append(row)
    if not before or not after:
        return None

    def loss(r):
        return (keep & ~r["passed"]).bit_count()

    least = min(map(loss, after))
    targets = [r for r in after if loss(r) == least]
    before.sort(key=lambda r: ((r["mask"] ^ task["witness"]).bit_count(), r["mask"]))
    targets.sort(key=lambda r: r["mask"])
    best = None
    for source in before:
        for target in targets:
            size = (source["mask"] ^ target["mask"]).bit_count()
            if best is None or size < best[0]:
                best = size, source, target
                if size == 1:
                    return source, target
    return best[1:]
