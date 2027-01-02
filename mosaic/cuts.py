"""Find interventions that leave the observed passing executions alone.

Treat each distinct predicate vector at one site as a row. For every
failing test a cut must contain at least one of its rows. A row seen on
a passing test is forbidden. This is a constraint on recorded paths,
not a proof that the next execution will follow them.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass

from .context_probe import MAX_ROWS, MAX_TESTS, columns
from .diagnosis import _conflict, labels
from .edits import bits
from .restoration import Choice, static


def request(sites):
    return [
        [s.path, s.owner, s.spans[1].line, list(s.paths), list(s.attributes)]
        if s.paths and s.kind != "scope"
        else None
        for s in sites
    ]


def _require(ok):
    if not ok:
        raise ValueError("invalid context evidence")


def _vectors(test_rows, width, count):
    """Do not impute missing fields. Retain only universally defined predicates."""
    common = (1 << width) - 1
    records = []
    _require(type(test_rows) is dict and test_rows)
    overflow = False
    for name, rows in test_rows.items():
        _require(name in {str(i) for i in range(count)})
        if rows is None:
            overflow = True
            continue
        _require(type(rows) is list and 0 < len(rows) <= MAX_ROWS)
        for pair in rows:
            _require(type(pair) is list and len(pair) == 2)
            valid, value = pair
            _require(
                type(value) is type(valid) is int
                and 0 <= value <= valid < 1 << width
                and not value & ~valid
            )
            common &= valid
            records.append((value, 1 << int(name)))
        _require(rows == sorted(rows) and len(set(map(tuple, rows))) == len(rows))
    if overflow:
        return None
    users = {}
    for value, test in records:
        value &= common
        users[value] = users.get(value, 0) | test
    return users, common


def _text(term, positive):
    op, name, arg = term
    if op == "same":
        return 1, name + (" is " if positive else " is not ") + arg
    if op == "present":
        obj, attr = name.rsplit(".", 1)
        return 0, ("" if positive else "not ") + f"hasattr({obj}, {attr!r})"
    if op == "type":
        return 3, f"type({name})" + (" is " if positive else " is not ") + arg
    if op == "subtype":
        expr = f"issubclass(type({name}), {arg}) and type({name}) is not {arg}"
        return 2, expr if positive else f"not ({expr})"
    if op == "none":
        return 4, name + (" is None" if positive else " is not None")
    if op == "truth":
        return 5, ("" if positive else "not ") + name
    raise ValueError("unknown observation")


@dataclass(frozen=True)
class Cut:
    choice: Choice
    covers: int
    rank: tuple


def _guards(i, site, terms, users, common, passed, ties=None):
    full = (1 << len(users)) - 1
    protected = sum(1 << k for k, m in enumerate(users.values()) if m & passed)
    if protected == full:
        return
    if not protected:
        hits = 0
        for use in users.values():
            hits |= use
        yield Cut(Choice(i, 1), hits, (0, 0, len(users), site.size(), 0, "", i))
        return
    # A guard keeps the submitted operation when true. Equivalent truth
    # columns need one representative on this observed domain.
    atoms = {}
    groups = {}
    flags = (
        {
            n
            for i_col, (k, n, t) in enumerate(terms)
            if k == "type" and t == "bool" and all(v & (1 << i_col) for v in users)
        }
        if ties is not None
        else set()
    )
    for bit in bits(common):
        yes = sum(1 << k for k, value in enumerate(users) if value & bit)
        if not yes or yes == full:
            continue
        for keep in (yes, full ^ yes):
            term = terms[bit.bit_length() - 1]
            score, expr = _text(term, keep == yes)
            if term[0] == "truth" and term[1] in flags:
                score = 1
            groups.setdefault(keep, []).append((score, len(expr), expr))
            atoms[keep] = min(atoms.get(keep, (99,)), (score, len(expr), expr))

    rows = list(users.values())
    candidates = {}

    def record(keep, weight, score, guard):
        if protected & ~keep or keep == full:
            return
        rank = (weight, score, (full ^ keep).bit_count(), site.size(), len(guard), guard, i)
        if keep not in candidates or rank < candidates[keep].rank:
            covered = 0
            for bit in bits(full ^ keep):
                covered |= rows[bit.bit_length() - 1]
            candidates[keep] = Cut(Choice(i, 1, guard), covered, rank)

    for keep, (score, _, guard) in atoms.items():
        record(keep, 1, score, guard)
    ordered = sorted(atoms, key=atoms.get)[:64]
    for x, y in itertools.combinations(ordered, 2):
        if x | y == full or x & y in (x, y):
            continue
        a, b = atoms[x], atoms[y]
        for op, keep in (("or", x | y), ("and", x & y)):
            if not protected & ~keep:
                record(keep, 2, a[0] + b[0], f"({a[2]}) {op} ({b[2]})")
    if ties is not None:
        for keep, cut in candidates.items():
            if keep in groups and len(groups[keep]) > 1:
                ties[i, cut.choice.guard] = [g for _, _, g in sorted(groups[keep])[1:5]]
    yield from sorted(candidates.values(), key=lambda c: c.rank)[:32]


def _disjoint(a, b):
    if a.path != b.path:
        return True
    x, y = a.spans[1], b.spans[1]
    return x.start != y.start and (x.end <= y.start or y.end <= x.start)


@dataclass(frozen=True)
class Joint:
    choices: tuple[Choice, Choice]

    def description(self, sites):
        return {"kind": "joint", "members": [a.description(sites) for a in self.choices]}

    def render(self, versions, sites):
        result = versions[1]
        for a in sorted(self.choices, key=lambda c: -sites[c.site].spans[1].start):
            result = sites[a.site].render((versions[0], result), 1, a.guard)
        return result


def _cover(options, sites, failures):
    options.sort(key=lambda c: c.rank)
    partial = []
    for x in options:
        if x.covers == failures:
            yield x.choice
        elif len(partial) < 128:
            partial.append(x)
    for a, b in itertools.combinations(partial, 2):
        if a.covers | b.covers == failures and _disjoint(
            sites[a.choice.site], sites[b.choice.site]
        ):
            yield Joint((a.choice, b.choice))


def select(sites, observations, passed, names, *, distinguish=False):
    _require(type(observations) is dict and 0 < len(names) <= MAX_TESTS)
    failures = ((1 << len(names)) - 1) ^ passed
    spec = request(sites)
    _require(observations.keys() <= {str(i) for i, s in enumerate(spec) if s})
    ties = {} if distinguish else None
    options, users, overflow = [], [], []
    for i, site in enumerate(sites):
        if str(i) not in observations:
            continue
        terms = columns(site.paths, site.attributes)
        result = _vectors(observations[str(i)], len(terms), len(names))
        if result is None:
            overflow.append(i)
            continue
        rows, common = result
        users.extend(rows.values())
        options.extend(_guards(i, site, terms, rows, common, passed, ties))
    # Exhibit passing tests occupying every observed context of one failure.
    # This argument applies even to arbitrary Boolean combinations of the
    # retained columns, independent of the proposal width limit.
    blocked = []
    for failure in bits(failures):
        edges = [m & passed for m in users if m & failure]
        if not all(edges):
            continue
        cover, exact = _conflict(edges, compact=True) if edges else (0, True)
        blocked.append(
            {
                "failure": names[failure.bit_length() - 1],
                "shared_with": labels(cover, names),
                "minimum": exact,
                "rows": len(edges),
            }
        )
    answer = list(itertools.islice(_cover(options, sites, failures), 64))
    summary = {
        "observed_sites": len(observations),
        "overflow": overflow,
        "contexts": len(users),
        "blocked": blocked,
        "cuts": len(answer),
    }
    # Agreement on this trace need not survive an earlier change of
    # control flow. Retain short rival guards for a trial or a later challenge.
    rivals = []
    if ties:
        for choice in answer:
            if not isinstance(choice, Choice):
                continue
            if alternatives := ties.get((choice.site, choice.guard)):
                summary.setdefault("ties", []).append(
                    {
                        "site": choice.site,
                        "guard": choice.guard,
                        "alternatives": alternatives,
                    }
                )
                rivals.extend(Choice(choice.site, 1, guard) for guard in alternatives)
    return itertools.chain(answer, rivals, static(sites)), summary
