"""All constant-free min/max programs consistent with observed output comparisons.

Each column belongs to one complete worker. Bit i of its pair records whether
the result at position i was >= the target, then whether it was strictly >.
Only these signs are needed. A single formula must work at every position.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from functools import reduce
from itertools import combinations, product
from operator import or_

from .diagnosis import minimal
from .edits import bits


@dataclass(frozen=True)
class Formula:
    """A maximum of minima (lower) or a minimum of maxima (upper)."""

    lower: bool
    terms: tuple[int, ...]

    @property
    def support(self):
        return reduce(or_, self.terms)

    def cost(self):
        return self.support.bit_count(), sum(t.bit_count() for t in self.terms), len(self.terms)

    def __call__(self, values):
        outer, inner = (max, min) if self.lower else (min, max)
        return outer(inner(values[b.bit_length() - 1] for b in bits(t)) for t in self.terms)


@dataclass(frozen=True)
class Bounds:
    lower: Formula
    upper: Formula
    workers: int

    @property
    def simplest_bound(self):
        return min((self.lower, self.upper), key=Formula.cost)

    def compact(self):
        """Reduce the number of worker calls. Return a proof flag for that count.

        A set can supply a fit exactly when it hits all intersections of
        lower and upper clauses. Removing supersets before intersecting
        leaves this condition unchanged. The original bounds still
        describe every fit. Reduced bounds only concern the chosen subset.
        """
        from .diagnosis import _conflict

        low = self.lower.terms
        high = self.upper.terms
        if len(low) * len(high) > 65536:
            return self, False
        constraints = {a & b for a, b in product(low, high)}
        # Prefer the earliest working pair in the observed history.
        viable = tuple(bits(reduce(or_, constraints)))
        if len(viable) > 64 or len(constraints) > 1024:
            return self, False
        for width in (1, 2):
            for indices in combinations(viable, width):
                active = sum(indices)
                if all(active & c for c in constraints):
                    return self._restricted(active), True
        mask, proved = _conflict(list(constraints), compact=True)
        reduced = self._restricted(mask)
        return reduced, proved or mask.bit_count() == 3

    def _restricted(self, mask):
        def keep(formula):
            return Formula(formula.lower, tuple(minimal(t & mask for t in formula.terms)))

        return Bounds(keep(self.lower), keep(self.upper), self.workers)

    def predict(self, values):
        """Return both attainable endpoints. They can agree on an incorrect result."""
        ordered(values)
        if len(values) != self.workers:
            raise ValueError("expected one value per worker")
        return self.lower(values), self.upper(values)


@dataclass(frozen=True)
class Contribution:
    """The exact requirements for one additional complete worker."""

    size: int
    lower: int
    upper: int

    def requirements(self):
        """Map zero-based positions to the required relation to the target."""
        return {
            bit.bit_length() - 1: (
                "==" if bit & self.lower & self.upper else ">=" if bit & self.lower else "<="
            )
            for bit in bits(self.lower | self.upper)
        }

    def misses(self, values, targets):
        """Return positions that would still block a fit after adding these results."""
        if len(values) != self.size or len(targets) != self.size:
            raise ValueError("expected every output position")
        failures = []
        for i, (v, t) in enumerate(zip(values, targets, strict=True)):
            ordered((t, v))
            if (self.lower >> i & 1 and v < t) or (self.upper >> i & 1 and v > t):
                failures.append(i)
        return failures


@dataclass(frozen=True)
class Conflict:
    """A shortest witness and the full contract for one more worker."""

    at_least: int
    at_most: int
    contribution: Contribution


def ordered(values):
    if not values:
        raise ValueError("expected comparable values")
    t = type(values[0])
    if t not in (bool, int, float, str) or any(
        type(v) is not t or (t is float and not math.isfinite(v)) for v in values
    ):
        raise ValueError("expected like-typed finite numbers, booleans or strings")


def fit(examples):
    """Fit (worker outputs, expected) pairs of scalars in a fixed worker order."""
    columns = None
    for i, (values, target) in enumerate(examples):
        if not values or i >= 2048 or len(values) > 256:
            raise ValueError("expected 1 to 256 workers and at most 2048 observations")
        ordered([target, *values])
        if columns is None:
            columns = [[0, 0] for _ in values]
        if len(columns) != len(values):
            raise ValueError("changed worker count")
        for pair, value in zip(columns, values, strict=True):
            pair[0] |= (value >= target) << i
            pair[1] |= (value > target) << i
    if not columns:
        raise ValueError("expected at least one example")
    return fit_signs(columns, [1] * (i + 1))


def fit_signs(columns, widths):
    """Solve from bitsets. Widths group adjacent output positions by example.

    Prefer a single conflicting position, then one example, then a pair.
    These are minimum-size obstructions in this expression class with this
    fixed set of workers. The bounds use all the observations.
    """
    if (
        not 1 <= len(columns) <= 256
        or not widths
        or any(type(w) is not int or w < 0 for w in widths)
    ):
        raise ValueError("invalid shape")
    n = sum(widths)
    if not 0 < n <= 2048 or any(
        type(a) is not int or type(b) is not int or not 0 <= a < 1 << n or b < 0 or b & ~a
        for a, b in columns
    ):
        raise ValueError("invalid comparison masks")
    above = [0] * n
    below = [0] * n
    for j, (weak, strict) in enumerate(columns):
        for i in range(n):
            above[i] |= ((weak >> i) & 1) << j
            below[i] |= (1 - ((strict >> i) & 1)) << j
    # At i, retain just the positions j where every worker high enough
    # at i overshoots at j. A new worker must cover every such pair.
    full = (1 << n) - 1
    lo = hi = 0
    best = None
    start = 0
    for width in widths:
        block = ((1 << width) - 1) << start
        for i in range(start, start + width):
            missing = full
            for bit in bits(above[i]):
                missing &= columns[bit.bit_length() - 1][1]
                if not missing:
                    break
            if not missing:
                continue
            lo |= 1 << i
            hi |= missing
            # Prefer one position, then one example, then two examples.
            distance = 0 if missing & (1 << i) else 1 if missing & block else 2
            first = (missing & (1 << i)) or (missing & block) or missing
            witness = distance, i, (first & -first).bit_length() - 1
            if best is None or witness < best:
                best = witness
        start += width
    if best:
        return Conflict(best[1], best[2], Contribution(n, lo, hi))
    return Bounds(
        Formula(True, tuple(minimal(above))), Formula(False, tuple(minimal(below))), len(columns)
    )
