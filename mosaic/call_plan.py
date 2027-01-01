"""Filter conditional repairs by the choices observed in earlier failed tests."""

from __future__ import annotations

from dataclasses import dataclass

from .call_facts import MAX_CALLS, RULES, expression
from .switches import conditions, guard, rank


@dataclass(frozen=True)
class Trace:
    """A test is a span of consecutive calls. Calls can repeat and tests can stop early."""

    visits: list
    columns: dict
    passed: int
    yes: int
    no: int
    chosen: int
    matches: tuple = ()

    @property
    def count(self):
        return sum(n for _, n in self.visits)

    def tests(self):
        offset = 0
        for i, n in self.visits:
            yield 1 << i, ((1 << n) - 1) << offset
            offset += n


def unpack(params, width, data, passed, plan, matches=()):
    """Validate a recorded trace and recover which implementation each call ran."""
    visits = data["visits"]
    if (
        len(visits) != width
        or any(type(i) is not int or type(n) is not int or n < 0 for i, n in visits)
        or sorted(i for i, _ in visits) != list(range(width))
        or type(passed) is not int
        or not 0 <= passed < 1 << width
    ):
        raise ValueError("unexpected test roster or result")
    total = sum(n for _, n in visits)
    if not 0 < total <= MAX_CALLS or any(n == 0 and not (1 << i) & passed for i, n in visits):
        raise ValueError(
            "a failing check did not reach the function, or the call trace was incomplete"
        )
    full = (1 << total) - 1
    columns = {}
    for raw, mask in data["columns"]:
        key = tuple(raw)
        if key in columns or type(mask) is not int or not 0 <= mask <= full or key[0] not in RULES:
            raise ValueError("invalid call facts")
        expression(key, params)
        columns[key] = mask
    chosen = full
    for raw, positive in plan["when"]:
        key = tuple(raw)
        if key not in columns or type(positive) is not bool:
            raise ValueError("routed calls fell outside the supported argument domain")
        chosen &= columns[key] if positive else full ^ columns[key]
    if any(type(m) is not int or not 0 <= m <= full for m in matches):
        raise ValueError("invalid agreements")
    return Trace(visits, columns, passed, plan["yes"], plan["no"], chosen, tuple(matches))


def partitions(traces):
    """Quotient by equivalent routing across all calls seen so far."""
    columns = dict(traces[0].columns)
    total = traces[0].count
    for trace in traces[1:]:
        columns = {
            k: mask | trace.columns[k] << total for k, mask in columns.items() if k in trace.columns
        }
        total += trace.count
    return list(columns.items()), (1 << total) - 1


def blocks(trace, region):
    """Each failure forbids a rectangle in the matrix of provider pairs.

    Find the providers which would replay every observed result on a
    side of this split. No calls on that side leave its choice unconstrained.
    """

    def owners(calls):
        if not calls:
            return (None,)
        if not trace.matches:
            if not calls & ~trace.chosen:
                return (trace.yes,)
            if not calls & trace.chosen:
                return (trace.no,)
            return ()
        # A provider may replay the result either by identity or through
        # measured value agreement on each call routed to that side.
        return [
            i
            for i, m in enumerate(trace.matches)
            if not calls
            & ~(
                m
                | (trace.chosen if trace.yes == i else 0)
                | (~trace.chosen if trace.no == i else 0)
            )
        ]

    for test, calls in trace.tests():
        if test & trace.passed:
            continue
        left = owners(calls & region)
        right = owners(calls & ~region)
        for a in left:
            for b in right:
                yield a, b


def exposure(trace, region):
    """The tests in which the new branch would be reached at least once."""
    return sum(test for test, calls in trace.tests() if calls & region)


def policy(params, columns, terms, a, b):
    return {
        "when": [[list(columns[i][0]), sign] for i, sign in terms],
        "condition": guard(columns, terms, params) if terms else "True",
        "yes": a,
        "no": b,
    }


def choose(params, names, traces, quality):
    """Use only past observations. Even an unrefuted plan must run for real."""
    order = sorted(quality, key=quality.get)
    columns, full = partitions(traces)
    target = (1 << len(names)) - 1
    best = handoff = None
    remaining = attempts = total = 0

    # Each candidate for a specialist is paired with one *original*
    # fallback. Until reaching that branch the fallback trace is unchanged.
    def offer(i, region, terms, reverse):
        nonlocal handoff
        trace = traces[i]
        hits = exposure(trace, region)
        if (hits | trace.passed) != target:
            return
        volume = (region & ((1 << trace.count) - 1)).bit_count()
        key = (hits.bit_count(), volume, len(terms), quality[i], terms, reverse)
        if handoff is None or key < handoff[0]:
            handoff = (key, i, hits, terms, reverse)

    for i in order:
        offer(i, full, (), False)
    for terms, region in conditions(columns, full, mode="single"):
        total += 1
        left = set()
        right = set()
        invalid = set()
        here = region
        for i, trace in enumerate(traces):
            for a, b in blocks(trace, here):
                if b is None:
                    left.add(a)
                elif a is None:
                    right.add(b)
                else:
                    invalid.add((a, b))
            if i in quality:
                offer(i, here, terms, False)
                offer(i, ~here, terms, True)
            here >>= trace.count
        for a in order:
            for b in order:
                if a == b:
                    continue
                attempts += 1
                if a in left or b in right or (a, b) in invalid:
                    continue
                remaining += 1
                price = rank(columns, terms, a, b, quality)
                if best is None or price < best[0]:
                    best = price, policy(params, columns, terms, a, b)
    if handoff is None:
        raise ValueError("no observed intervention reaches every failed test")
    key, i, hits, terms, reverse = handoff
    specialist = policy(params, columns, terms, i if reverse else -1, -1 if reverse else i)

    def labels(mask):
        return [name for j, name in enumerate(names) if mask >> j & 1]

    specialist.update(
        fallback=i,
        affected=labels(hits),
        fix=labels(target ^ traces[i].passed),
        preserve=labels(traces[i].passed),
        calls_on_fallback=key[1],
    )
    return {
        "partitions": total,
        "pairs": attempts,
        "blocked": attempts - remaining,
        "remaining": remaining,
        "proposal": best[1] if best else None,
        "specialist": specialist,
    }
