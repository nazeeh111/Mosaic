"""Remove each failed worker in turn, then check the exact one-worker request."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

from mosaic.lattice import Bounds, fit_signs

from .evidence import require, sha
from .verify_collective import load
from .verify_lattice import ARCHIVES, INPUTS, PUBLIC
from .verify_lattice_tail import PUBLIC as TAIL
from .verify_lattice_tail import screened


def complete(signs, n):
    """Definition of feasibility, directly as intersections of worker sets."""
    above = {frozenset(i for i, (ge, _) in enumerate(signs) if ge >> s & 1) for s in range(n)}
    below = {frozenset(i for i, (_, gt) in enumerate(signs) if not (gt >> s & 1)) for s in range(n)}
    return all(a & b for a in above for b in below)


def check(columns, widths, outcomes):
    if len(columns) < 2:
        return
    size = sum(widths)
    possible = complete(columns, size)
    for i, (weak, strict) in enumerate(columns):
        rest = columns[:i] + columns[i + 1 :]
        task = fit_signs(rest, widths)
        if isinstance(task, Bounds):
            require(possible, "adding a worker destroyed a fit")
            outcomes["fit_before"] += 1
            continue
        # -1,0,1 are an independent scalar representation of the stored relations.
        answer = [1 if strict >> j & 1 else 0 if weak >> j & 1 else -1 for j in range(size)]
        request = task.contribution
        satisfied = not request.misses(answer, [0] * size)
        require(satisfied == possible, "one-worker prediction")
        weak_only = answer[task.at_least] >= 0 and answer[task.at_most] <= 0
        insist = all(answer[j] == 0 for j in request.requirements())
        require((not possible or weak_only) and (possible or not insist), "contradictory controls")
        outcomes.update(
            tested=1,
            restored=int(satisfied),
            insufficient=int(not satisfied),
            accepted_by_short_witness_only=int(weak_only and not possible),
            lost_by_requiring_equality=int(not insist and possible),
            unconstrained_positions=size - (request.lower | request.upper).bit_count(),
            total_positions=size,
            wholly_wrong=int(possible and all(answer)),
        )


def run(raw, search, tail=None):
    require(search["pin"]["inputs"] == sha(raw), "wrong inputs")
    outcomes = Counter()
    for path in ARCHIVES:
        for row in load(path)["cases"]:
            key = str(row["id"])
            if tail:
                sets = screened(row)
                if key not in tail["rows"]:
                    require(not list(sets), "absent task")
                    continue
                record = tail["rows"][key]
                obs = record["obs"]
            else:
                sets = (
                    (i, g)
                    for i, g in enumerate(row["pools"])
                    if isinstance(row["plans"]["compose"][i], list)
                )
                obs = raw["rows"][key]
            for _, pool in sets:
                columns = [
                    obs["columns"][str(i)]
                    for i in pool
                    if i != row["base"] and obs["columns"][str(i)] is not None
                ]
                if len(columns) >= 2:
                    outcomes["groups"] += 1
                    check(columns, obs["shape"][1], outcomes)
    return outcomes


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--tail", nargs="?", const=TAIL, type=Path)
    a = p.parse_args()
    print(dict(run(load(INPUTS), load(PUBLIC), load(a.tail) if a.tail else None)))
