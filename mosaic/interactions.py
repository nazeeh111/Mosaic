"""Run complementary programs to distinguish even checks with no passing witness.

A model suggests one experiment. Nothing inferred here can count as a pass,
exclude an edit from exhaustive search, or justify an impossibility claim.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from itertools import combinations

from .conjunctions import split
from .edits import bits

MAX_AXES = 96


@lru_cache(maxsize=MAX_AXES)
def columns(size):
    """Assign edit columns so each pair disagrees on a distinct set of rows."""
    if not 2 <= size <= MAX_AXES:
        raise ValueError("expected 2 to 96 change groups")
    codes = []
    differences = set()
    code = 0
    while len(codes) < size:
        while any(code ^ x in differences for x in codes):
            code += 1
        differences.update(code ^ x for x in codes)
        codes.append(code)
        code += 1
    return tuple(codes)


def schedule(axes):
    """Try the opposite endpoint, then a question and its complement."""
    full = sum(axes)
    codes = columns(len(axes))
    yield full
    rows = [
        sum(a for a, c in zip(axes, codes, strict=True) if c & digit)
        for digit in bits((1 << codes[-1].bit_length()) - 1)
    ]
    for row in sorted(rows, key=lambda m: abs(2 * m.bit_count() - full.bit_count())):
        yield row
        yield full ^ row


def _groups(space, left, right):
    """A choice toggles one connected component between two versions."""
    delta = left ^ right
    edges = {b: (space.conflicts[b] | b) & delta for b in bits(delta)}
    for src, dst in space.needs:
        if src & delta and dst & delta and not dst & left & right:
            for b in bits(delta & (src | dst)):
                edges[b] |= delta & (src | dst)
    while delta:
        group = 0
        pending = delta & -delta
        while pending:
            item = pending & -pending
            group |= item
            pending = (pending | edges[item]) & ~group
        delta ^= group
        yield group


def assignment(edges):
    """Solve implications between two choices per group. Prefer the first."""
    # Nodes 2i and 2i+1 mean option zero and one for group i. The
    # contrapositive of every implication is present as well.
    reachable = [out | 1 << i for i, out in enumerate(edges)]
    for i, forced in enumerate(reachable):
        selected = 1 << i
        for j, prior in enumerate(reachable):
            if prior & selected:
                reachable[j] |= forced
    decided = choice = 0
    for i in range(0, len(edges), 2):
        zero = 1 << i
        one = zero << 1
        if not decided & (zero | one):
            decided |= reachable[i + int(bool(reachable[i] & one))]
        if decided & one:
            choice |= 1 << (i // 2)
    if any((decided >> i) & 3 == 3 for i in range(0, len(edges), 2)):
        return None
    return choice


def consensus(axes, rows, target):
    """Find a program supported by every surviving pair explanation.

    For a given pair and setting, one bit per check summarizes all rows.
    Opposite outcomes at the same setting disprove that explanation.
    A missing cell is never affirmative evidence.
    """
    edges = [0] * (2 * len(axes))
    covered = 0
    forbidden = 0
    for i, j in combinations(range(len(axes)), 2):
        a, b = axes[i], axes[j]
        yes, no = [0] * 4, [0] * 4
        contrary = 0
        for mask, score in rows.items():
            key = 2 * bool(mask & a) + bool(mask & b)
            yes[key] |= score
            no[key] |= target & ~score
            contrary |= yes[key] & no[key]
        # Four measured failures on all four settings also rule out
        # this pair as an explanation compatible with a repair.
        viable = target & ~(contrary | (no[0] & no[1] & no[2] & no[3]))
        covered |= viable
        for key, passed in enumerate(yes):
            if viable & ~passed:
                # Selecting this setting lacks a witness for some surviving
                # check. Each half therefore implies the opposite of the other.
                x, y = 2 * i + key // 2, 2 * j + key % 2
                edges[x] |= 1 << (y ^ 1)
                edges[y] |= 1 << (x ^ 1)
                forbidden += 1
    choice = assignment(edges)
    if choice is None or not covered:
        return covered, None
    mask = sum(axes[i] for i in range(len(axes)) if choice & (1 << i))
    return covered, (mask, {"supported": covered.bit_count(), "forbidden": forbidden})


@dataclass(frozen=True)
class Experiment:
    origin: int
    axes: tuple[int, ...]
    trials: tuple[int, ...]

    @classmethod
    def plan(cls, space):
        """Prefer independent toggles. Also allow conflicting implementations."""
        if not 2 <= len(space.items) <= 2 * MAX_AXES:
            return None
        # Avoid making generated wrappers or compositions mandatory.
        union = 0
        for m in space.originals:
            union |= m
        if space.valid(union) and space.parses(union):
            left, right = 0, union
        else:
            sources = sorted({m for m in space.originals if space.valid(m)})[:32]
            left, right = max(
                combinations([0, *sources], 2),
                key=lambda p: (p[0] ^ p[1]).bit_count(),
                default=(0, 0),
            )
        axes = tuple(_groups(space, left, right))
        if not 2 <= len(axes) <= MAX_AXES:
            return None
        return cls(left, axes, (left, *(left ^ m for m in schedule(axes))))

    def propose(self, space, rows, unknown, seen, target):
        if len(rows) * len(self.axes) ** 2 > 2_000_000 or target.bit_length() > 4096:
            return None
        # Consider only observations on these axes. An intermediate change
        # inside an atomic group has no value in its two-option table.
        all_changes = sum(self.axes)
        local = {}
        for mask, score in rows.items():
            delta = self.origin ^ mask
            if unknown.get(mask) or delta & ~all_changes:
                continue
            if all(delta & g in (0, g) for g in self.axes):
                local[delta] = score
        info = {"origin": self.origin, "groups": len(self.axes)}
        trial = next(
            (m for m in self.trials if m not in seen and space.valid(m) and space.parses(m)),
            None,
        )
        # Stay on the distinguishing schedule until a check refutes
        # *every* pair that could admit a solution. Only then learn more
        # general dependencies. Check the actual program in either case.
        covered, proposal = consensus(self.axes, local, target)
        if covered != target and len(local) < 64:
            step = split(self.axes, local, target, [m ^ self.origin for m in self.trials])
            if step is not None:
                delta, why = step
                mask = self.origin ^ delta
                if mask not in seen and space.valid(mask) and space.parses(mask):
                    return mask, {**info, **why, "unexplained": (target ^ covered).bit_count()}
        if proposal is not None and (covered == target or trial is None):
            delta, reason = proposal
            mask = self.origin ^ delta
            if mask not in seen and space.valid(mask) and space.parses(mask):
                return mask, {"arm": "interactions", **info, **reason}
        if trial is not None:
            return trial, {"arm": "distinguish", **info, "row": self.trials.index(trial)}
        return None
