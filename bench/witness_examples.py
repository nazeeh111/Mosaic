"""Check the next-worker examples against combinations of real, recorded rows."""

from __future__ import annotations

import itertools
import json
import time
from collections import Counter

from mosaic.diagnosis import contrast, diagnose, examples

from .certificate_study import controlled, primary
from .verify_transfer import RESULTS, digest, require


def compare(rows, n):
    """Use sets and direct subset enumeration for an independent lower bound."""
    names = list(range(n))
    task = diagnose(rows, names, False)
    trace = [
        {"tree": str(m), "mask": m, "passed": passed, "evidence": i}
        for i, (m, passed) in enumerate(rows.items(), 1)
    ]
    card = examples(trace, names, task, lambda _: True)
    default = contrast(trace, names, task, lambda _: True)
    keep = set(task["preserve"])
    passed = {str(m): {j for j in names if score & (1 << j)} for m, score in rows.items()}
    require(len(keep) == max(map(len, passed.values())), "inferior witness")
    gains = {k: v - keep for k, v in passed.items() if v - keep}
    target = set().union(*gains.values())
    chosen = card["by_tree"]
    assigned = []
    for key, labels in chosen.items():
        require(labels and set(labels) <= gains[key], "unsupported assignment")
        assigned.extend(labels)
    require(sorted(assigned) == sorted(target), "missing or duplicate example")
    # Stop at the first size with a cover. Equal columns can share one tree.
    columns = set(map(frozenset, gains.values()))
    size = next(
        k
        for k in range(len(chosen) + 1)
        if any(set().union(*group) == target for group in itertools.combinations(columns, k))
    )
    require(not card["minimum_cardinality"] or size == len(chosen), "incorrect minimum")
    for j in task["missing"]:
        answer = contrast(trace, names, task, lambda _: True, j)
        loss = min((len(keep - v) for v in passed.values() if j in v), default=None)
        require(answer["lower"] == answer["upper"] == loss, "wrong loss bound")
        other = answer["alternative"]
        if loss is None:
            require(other is None, "invented gain")
        else:
            actual = passed[other["tree"]]
            require(j in actual and len(keep - actual) == loss, "wrong alternative")
            require(set(other["losses"]) == keep - actual and not other["unmeasured"], "losses")

    first = {next(k for k, v in gains.items() if j in v) for j in target}
    greedy = []
    rest = target.copy()
    while rest:
        key = max(gains, key=lambda k: len(rest & gains[k]))
        greedy.append(key)
        rest -= gains[key]
    totals = Counter(
        misses=1,
        missing=len(task["missing"]),
        demonstrated=len(target),
        any_example=int(bool(target)),
        default_example=int(default["alternative"] is not None),
        several_required=int(size > 1),
        all_missing_demonstrated=int(target == set(task["missing"])),
        all_helpful=len(gains),
        first=len(first),
        greedy=len(greedy),
        selected=len(chosen),
        minimum=size,
        unproved=int(not card["minimum_cardinality"]),
        suboptimal=int(size < len(chosen)),
    )
    return totals, [task["witness"], task["missing"], default, card, size]


def measure(panel):
    totals = Counter()
    decisions = []
    for case, method, rows, n, _ in panel:
        totals["tables"] += 1
        if (1 << n) - 1 in rows.values():
            totals["public_pass"] += 1
            continue
        counts, proof = compare(rows, n)
        totals.update(counts)
        decisions.append([case, method, proof])
    require(totals["tables"] == totals["public_pass"] + totals["misses"], "denominator")
    return {"totals": dict(totals), "decisions": digest(decisions)}


def panels():
    return {
        "issues": measure(primary()),
        "controlled": measure(controlled(RESULTS / "experience.jsonl.gz")),
    }


if __name__ == "__main__":
    start, cpu = time.monotonic(), time.process_time()
    result = panels()
    result["verification_seconds"] = {
        "wall": time.monotonic() - start,
        "cpu": time.process_time() - cpu,
    }
    print(json.dumps(result, indent=2))
