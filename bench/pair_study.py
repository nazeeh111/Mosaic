"""Check measured contrasts by directly comparing all ordered pairs of programs."""

from __future__ import annotations

import gzip
import json
import time
from collections import Counter
from pathlib import Path

from mosaic.diagnosis import diagnose, isolate

from .certificate_study import controlled
from .evidence import require, sha

ROOT = Path(__file__).with_name("results")


def transfer():
    _, episodes = json.loads(gzip.decompress((ROOT / "distance.json.gz").read_bytes()))
    require(len(episodes) == 216, "missing episode")
    for e in episodes:
        require(len(e["methods"]) == 16, "missing method")
        for arm, row in e["methods"].items():
            table = dict(row["trace"])
            require(0 in table and len(table) == len(row["trace"]), "incomplete trace")
            yield e["name"], [e["seed"], arm], table, 48, None


def compare(table, names):
    trace = [{"mask": mask, "passed": score, "tree": str(mask)} for mask, score in table.items()]
    card = diagnose(table, names, False)
    keep = set(card["preserve"])
    checks = {m: {n for n in names if v & (1 << n)} for m, v in table.items()}
    changes = {m: {i for i in range(m.bit_length()) if m & (1 << i)} for m in table}
    same = [m for m, v in checks.items() if v == keep]
    witness = card["witness"]
    seen = set().union(*checks.values()) - keep
    counts = Counter(misses=1, gaps=len(card["missing"]), demonstrated=len(seen))
    wins = []
    for n in sorted(seen):
        p, q = isolate(trace, names, card, lambda _: True, n)
        left, right = p["mask"], q["mask"]
        choices = [
            (len(keep - passed), len(changes[a] ^ changes[b]), a, b)
            for a in same
            for b, passed in checks.items()
            if n in passed
        ]
        loss, steps, *_ = min(choices)
        regular = min(row[:2] for row in choices if row[2] == witness)
        require(
            (loss, steps, left, right) in choices and regular[0] == loss,
            "incorrect endpoint pair",
        )
        counts.update(
            fixed_edits=regular[1],
            pair_edits=steps,
            fixed_one=int(regular[1] == 1),
            pair_one=int(steps == 1),
            shortened=int(steps < regular[1]),
        )
        wins.append([n, left, right, loss, regular[1], steps])
    counts["any_shorter"] += int(counts["shortened"] > 0)
    counts["with_example"] += int(bool(seen))
    return counts, [witness, wins]


def measure(rows):
    decisions = []
    counts = Counter()
    for case, method, table, n, _ in rows:
        counts["tables"] += 1
        if (1 << n) - 1 in table.values():
            counts["passed"] += 1
            continue
        row, proof = compare(table, list(range(n)))
        counts.update(row)
        decisions.append([case, method, proof])
    return {"counts": dict(counts), "decisions": sha(decisions)}


if __name__ == "__main__":
    start, cpu = time.perf_counter(), time.process_time()
    for panel in [controlled(ROOT / "experience.jsonl.gz"), transfer()]:
        print(json.dumps(measure(panel)), flush=True)
    print("cpu", time.process_time() - cpu, "wall", time.perf_counter() - start)
