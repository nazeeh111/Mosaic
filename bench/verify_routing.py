"""Independent stdlib auditor. Rebuild decisions by enumerating every legal order.

This script imports neither Mosaic nor the benchmark runner. Run it after
bench.route_study has materialized the pinned inputs and the outcome file.
"""

import argparse
import collections
import hashlib
import itertools
import json
import math
import random
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(root, raw):
    manifest = json.loads((ROOT / "routing.json").read_text())
    data = {}
    for source, lock in manifest["models"].items():
        label = source[21:]
        path = root / "modern" / source
        payload = Path(str(path) + ".json").read_bytes()
        metadata = Path(str(path) + ".yaml").read_bytes()
        require(hashlib.sha256(payload).hexdigest() == lock["data"], label + " labels")
        require(hashlib.sha256(metadata).hexdigest() == lock["meta"], label + " metadata")
        table = json.loads(payload)
        score = 100 * len([r for r in table.values() if r["resolved"]]) / len(table)
        reported = float(re.search(r"^  resolved: ([\d.]+)", metadata.decode(), re.MULTILINE)[1])
        if raw or abs(score - reported) <= 0.05:
            data[label] = table
    require(len(data) == (12 if raw else 11), "model quarantine")
    skip = {v["id"] for v in json.loads((ROOT / "sources.json").read_text())["tasks"].values()}
    skip.update("astropy__astropy-" + n for n in ["12907", "13033", "13236"])
    ids = set.intersection(*(set(col) for col in data.values())) - skip
    clean = {
        q for q in ids if all(c[q]["cost"] > 0 and c[q]["api_calls"] > 0 for c in data.values())
    }
    require(len(clean) == (476 if raw else 485), "exclusion count")
    return {
        q: {k: (v[q]["cost"], v[q]["resolved"], v[q]["api_calls"]) for k, v in data.items()}
        for q in sorted(clean)
    }


def replay(row, order):
    paid = calls = 0
    choices = []
    for agent in order:
        choices.append(agent)
        cost, success, count = row[agent]
        paid += cost
        calls += count
        if success:
            break
    return {"attempts": choices, "solved": success, "usd": paid, "calls": calls}


def best_order(train, names, loss, failed, group=None):
    # Score continuations by realized loss on each compatible training issue.
    live = [(k.rsplit("-", 1)[0], v) for k, v in train.items() if all(not v[m][1] for m in failed)]
    local = sum(f == group for f, _ in live)
    examples = []
    for family, row in live:
        weight = 1.0
        if group == family:
            weight += len(live) / (20 + local)
        for m, paid in failed.items():
            if paid is not None:
                ratio = paid / row[m][0]
                weight *= max(0.05, min(ratio, 1 / ratio))
        examples.append((weight, row))
    baseline = sum(w * loss for w, _ in examples)
    best = baseline
    order = ()
    for length in range(1, 4 - len(failed)):
        for seq in itertools.permutations(sorted(set(names) - set(failed)), length):
            value = 0.0
            for weight, row in examples:
                spent = 0.0
                for agent in seq:
                    cost, solved, _ = row[agent]
                    spent += cost
                    if solved:
                        break
                else:
                    spent += loss
                value += weight * spent
            if value < best - 1e-10:
                best, order = value, seq
    return list(order)


def check(rows, arm, loss, report):
    subset = [r["methods"][arm] for r in rows]
    target = report["stats"][arm]
    n = len(rows)
    solved = len([s for s in subset if s["solved"]])
    cost = math.fsum(s["usd"] for s in subset)
    attempts = sum(len(s["attempts"]) for s in subset)
    expected = {
        "solved": solved,
        "misses": n - solved,
        "cost": cost,
        "per_success": cost / solved,
        "attempts": attempts,
        "unsuccessful_attempts": attempts - solved,
        "on_misses": math.fsum(s["usd"] for s in subset if not s["solved"]),
        "api_calls": sum(s["calls"] for s in subset),
        "loss_per_issue": (cost + (n - solved) * loss) / n,
    }
    for k, v in expected.items():
        require(math.isclose(target[k], v, abs_tol=1e-9), arm + " " + k)


def verify(matrix, loss, report):
    records = {row["issue"]: row for row in report["outcomes"]}
    require(len(records) == len(report["outcomes"]) and matrix.keys() == records.keys(), "case set")
    folds = {
        key: int.from_bytes(hashlib.sha256(key.encode()).digest(), "big") % 5 for key in matrix
    }
    candidates = sorted(next(iter(matrix.values())))
    for fold in range(5):
        train = {k: v for k, v in matrix.items() if folds[k] != fold}
        first = min(candidates, key=lambda m: sum(row[m][0] for row in train.values()))
        ranked = sorted(candidates, key=lambda m: -sum(row[m][1] for row in train.values()))
        base = {
            "cheap": [first],
            "best": ranked[:1],
            "escalate": [first] + [n for n in ranked if n != first][:2],
            "fixed": [first] + best_order(train, candidates, loss, {first: None}),
        }
        groups = {}
        for key, test in matrix.items():
            if folds[key] != fold:
                continue
            actual = records[key]
            require(actual["fold"] == fold, key + " fold")
            require(actual["oracle"] == any(e[1] for e in test.values()), key + " ceiling")
            group = key.rsplit("-", 1)[0]
            if group not in groups:
                groups[group] = best_order(train, candidates, loss, {first: None}, group)
            sequences = {**base, "family": [first] + groups[group], "dynamic": [first]}
            dynamic = sequences["dynamic"]
            while not test[dynamic[-1]][1] and len(dynamic) < 3:
                failed = {model: test[model][0] for model in dynamic}
                sequence = best_order(train, candidates, loss, failed, group)
                if not sequence:
                    break
                dynamic.append(sequence[0])
            for arm, order in sequences.items():
                require(replay(test, order) == actual["methods"][arm], key + " " + arm)
    for arm in sequences:
        check(report["outcomes"], arm, loss, report)
    diffs = []
    counts = collections.Counter()
    for row in report["outcomes"]:
        a = row["methods"]["dynamic"]
        b = row["methods"]["fixed"]
        counts[a["solved"] - b["solved"]] += 1
        diffs.append((a["usd"] + loss * (not a["solved"])) - (b["usd"] + loss * (not b["solved"])))
    delta = report["delta"]
    require(
        (delta["wins"], delta["losses"], delta["ties"]) == (counts[1], counts[-1], counts[0]),
        "pairs",
    )
    n = len(matrix)
    require(abs(math.fsum(diffs) / n - delta["mean"]) < 1e-10, "mean loss")
    rng = random.Random(31337)
    boot = sorted(sum(diffs[int(rng.random() * n)] for _ in range(n)) / n for _ in range(5000))
    require(
        all(abs(a - b) < 1e-9 for a, b in zip([boot[125], boot[4874]], delta["interval"])),
        "interval",
    )
    return len(records) * len(sequences)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", action="store_true")
    parser.add_argument("--data", type=Path, default=ROOT.parent / "work")
    options = parser.parse_args()
    data = read(options.data, options.raw)
    file = "routing-results.json" if options.raw else "routing-clean.json"
    result = json.loads((options.data / file).read_text())
    require(set(result["plans"]) == {"0.5", "2.0", "10.0"}, "incomplete report")
    for name, plan in result["plans"].items():
        print(name, verify(data, float(name), plan), "case-policy rows verified", flush=True)
