"""Test at most one missing observation at a time, against complete archived tables."""

from __future__ import annotations

import argparse
import time
from collections import Counter, defaultdict
from pathlib import Path

from mosaic.diagnosis import _conflict, nearest, refine
from mosaic.edits import bits

from .certificate_study import controlled, minimum, primary
from .evidence import require, save, sha
from .verify_transfer import RESULTS, convert, rows

ARMS = ("row", "ordered", "frequency", "targeted")


def initial(table, count, early):
    target = (1 << count) - 1
    late = target ^ early
    unknown = {}
    for m, passed in table.items():
        if not m or passed == target:
            continue
        if passed & early != early:
            skipped = late
        else:
            first = late & ~passed
            skipped = late & ~((first & -first) * 2 - 1)
        if skipped:
            unknown[m] = skipped
    upper = {m: v | unknown.get(m, 0) for m, v in table.items()}
    require(
        {m for m, v in upper.items() if v == target}
        == {m for m, v in table.items() if v == target},
        "missed solution",
    )
    return upper, unknown


def bound(table, upper, unknown):
    best = nearest(table)
    rank = (best.bit_count(), best)
    score = table[best].bit_count()
    needed = unknown.get(best, 0).bit_count()
    for m, value in upper.items():
        if m != best:
            tie = (m.bit_count(), m) < rank
            needed += max(0, value.bit_count() - score + int(tie))
    return needed


def choose(arm, upper, unknown, mask, reason, target, risk):
    candidates = unknown[mask]
    if arm == "row":
        return candidates
    if arm == "ordered":
        return candidates & -candidates
    if arm == "targeted" and reason == "core":
        core, _ = _conflict([target ^ (r & ~unknown.get(m, 0)) for m, r in upper.items()], True)
        candidates &= core
    require(candidates, "no progress")
    return max(bits(candidates), key=risk.__getitem__)


def replay(table, upper, unknown, n, arm, size):
    start, cpu = time.monotonic(), time.process_time()
    ids = list(range(n))
    target = (1 << n) - 1
    upper, unknown = upper.copy(), unknown.copy()
    trial = []
    risk, failed, seen = {}, {}, {}
    if arm in ("frequency", "targeted"):
        for i in ids:
            bit = 1 << i
            seen[bit] = 2 + len(table) - sum(bool(x & bit) for x in unknown.values())
            failed[bit] = 1 + sum(not v & bit for v in upper.values())
            risk[bit] = failed[bit] / seen[bit]
    total = 0
    while True:
        report, request = refine(upper, unknown, ids, False)
        if not request:
            break
        key, reason = request
        ask = choose(arm, upper, unknown, key, reason, target, risk)
        require(ask and not ask & ~unknown[key], "repeated command")
        passed = table[key] & ask
        upper[key] = (upper[key] & ~ask) | passed
        unknown[key] ^= ask
        if not unknown[key]:
            del unknown[key]
        if risk:
            seen[ask] += 1
            failed[ask] += int(not passed)
            risk[ask] = failed[ask] / seen[ask]
        total += ask.bit_count()
        trial.append((key, ask, reason))
    elapsed = time.monotonic() - start
    spent = time.process_time() - cpu
    best = report["witness"]
    require(best == nearest(table) and best not in unknown, "changed witness")
    require(set(report["preserve"]) == {i for i in ids if table[best] & (1 << i)}, "changed passes")
    conflict = sum(1 << i for i in report["incompatible"])
    require(all(conflict & ~x for x in upper.values()), "unsupported conflict")
    require(set(report["drop_witnesses"]) == set(report["incompatible"]), "missing witness")
    for i, m in report["drop_witnesses"].items():
        known = upper[m] & ~unknown.get(m, 0)
        require(not (conflict ^ (1 << i)) & ~known, "unobserved deletion witness")
    proof = report["core_minimum_cardinality"]
    require(not proof or conflict.bit_count() == size, "incorrect minimum")
    return {
        "extra": total,
        "steps": len(trial),
        "unproven": int(not proof),
        "nonminimum": int(size != conflict.bit_count()),
        "seconds": elapsed,
        "cpu": spent,
    }, [best, conflict, proof, trial]


def larger(exclusions):
    for raw in rows(RESULTS / "partial.jsonl"):
        c = convert(raw, encode=False)
        case = c["case"]
        if c["status"] != "scored":
            exclusions[case] = "unscored"
            continue
        r = c["result"]
        names = c["full"]
        require(set(c["public"]) <= set(names), "misaligned tests")
        early = sum(1 << i for i, k in enumerate(names) if k in c["public"])
        table = {}
        for m, key in enumerate([r["base"], *r["inputs"]]):
            tests = r["evidence"]["gate-" + key]["passed"]
            if not tests or sorted(tests) != names:
                exclusions.setdefault(case, []).append(key)
                continue
            table[m] = sum(1 << i for i, k in enumerate(names) if tests[k])
        require(0 in table and len(table) > 1, "no inputs")
        yield case, "inputs", table, len(names), [early]


def assess(stream):
    totals = Counter()
    by_case = defaultdict(Counter)
    digest_table = []
    first_loss = {}
    for case, method, table, count, splits in stream:
        size = minimum(table, count)
        for early in splits:
            upper, unknown = initial(table, count, early)
            full = count * len(table)
            initial_calls = full - sum(u.bit_count() for u in unknown.values())
            lower = bound(table, upper, unknown) if size else 0
            record = {
                "runs": 1,
                "solves": int(not size),
                "misses": int(bool(size)),
                "full": full,
                "initial": initial_calls,
                "lower": lower,
                "trees": len(table),
            }
            trace = []
            for arm in ARMS:
                if size:
                    stats, details = replay(table, upper, unknown, count, arm, size)
                else:
                    stats = {
                        "extra": 0,
                        "steps": 0,
                        "unproven": 0,
                        "nonminimum": 0,
                        "seconds": 0,
                        "cpu": 0,
                    }
                    details = [k for k, v in table.items() if v == (1 << count) - 1]
                require(lower <= stats["extra"] <= full - initial_calls, "command count")
                record.update({arm + "_" + k: v for k, v in stats.items()})
                record[arm + "_total"] = initial_calls + stats["extra"]
                trace.append(sha(details))
            for arm in ARMS[:-1]:
                delta = record[arm + "_total"] - record["targeted_total"]
                record[arm + "_saved"] = int(delta > 0)
                record[arm + "_equal"] = int(delta == 0)
                record[arm + "_worse"] = int(delta < 0)
                if delta < 0:
                    first_loss.setdefault(arm, [case, method, early, -delta])
            digest_table.append([case, method, early, trace])
            by_case[case].update(record)
            totals.update(record)
    return {
        "totals": dict(totals),
        "cases": dict(by_case),
        "orders": sha(digest_table),
        "first_losses": first_loss,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    omissions = {}
    for name, stream in [
        ("issues", primary()),
        ("larger", larger(omissions)),
        ("controlled", controlled(RESULTS / "experience.jsonl.gz")),
    ]:
        file = args.out / (name + ".json")
        if file.exists():
            raise ValueError("use a fresh directory")
        result = assess(stream)
        if name == "larger":
            result["exclusions"] = omissions
        save(file, result)
        print(name, result["totals"], flush=True)


if __name__ == "__main__":
    main()
