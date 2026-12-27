"""Standalone reproduction of the repository panel from its original shard logs.

This verifier uses no Mosaic code and never invokes an agent. It enumerates
actual pairs of trial IDs, separately from the conditional-mean estimator.
"""

import argparse
import csv
import hashlib
import io
import itertools
import json
import math
import random
import statistics
import urllib.request
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

TAG = "256f8d5577d87d7df37b2e63b49e6f87e35a47e2"
STUDY = "2026-11-16-frontier-shootout"
ROOT = f"https://raw.githubusercontent.com/garrytan/g-harness-evals/{TAG}/docs/benchmarks/{STUDY}"
ARCHIVE = "dcdbe6b8d0c0ab38470b16cdee08bc56bc18da3790f380ecf676bf88bfaa0c6a"
HERE = Path(__file__).parent


def require(test, note):
    if not test:
        raise ValueError(note)


def same(a, b):
    if a is None or b is None:
        require(a is b, "undefined statistic")
    else:
        require(math.isclose(a, b, abs_tol=1e-9, rel_tol=1e-10), f"{a} != {b}")


def rows(directory):
    logs = {}
    pins = json.loads((HERE / "shards.json").read_bytes())
    for name, key in pins.items():
        src = directory / (name + ".jsonl")
        if not src.is_file():
            with urllib.request.urlopen(
                f"{ROOT}/results/shards/{name}/trials.jsonl", timeout=90
            ) as resp:
                payload = resp.read(3_000_000)
            require(hashlib.sha256(payload).hexdigest() == key, "changed upstream shard")
            src.write_bytes(payload)
        payload = src.read_bytes()
        require(hashlib.sha256(payload).hexdigest() == key, "shard mismatch " + name)
        logs[name] = [json.loads(line) for line in payload.splitlines()]
    zip_path = directory / "all-runs.zip"
    require(hashlib.sha256(zip_path.read_bytes()).hexdigest() == ARCHIVE, "mismatched ZIP")
    with zipfile.ZipFile(zip_path) as z:
        raw = z.read("g-harness-evals-all-runs-v1/runs.csv")
    checks = {}
    for line in csv.DictReader(io.StringIO(raw.decode())):
        if line["study"] != STUDY or line["counted"] != "1" or not line["setup"].startswith("swe-"):
            continue
        folder = line["record_file"].split("/")[2]
        numbered = int(line["record_url"].split("#L")[1])
        record = logs[folder][numbered - 1]
        uid = record["trial_id"]
        require(uid not in checks and line["run_id"] == STUDY + ":" + uid, "duplicate ID")
        for a, b in [
            ("model", "model"),
            ("harness", "harness"),
            ("setup", "cell"),
            ("task", "task"),
            ("ended", "termination"),
        ]:
            require(record[b] == line[a], "source " + a)
        same(record["frontier"]["attempt"], int(line["attempt"]))
        bill = record["usage"]
        same(bill["usd_reserved"], float(line["cost_held_usd"]))
        same(bill["usd"] - bill["usd_reserved"], float(line["cost_usd"]))
        same(bill["requests"], int(line["requests"]))
        same(record["wall_ms"], 1000 * float(line["seconds"]))
        passed = record["grade"] == "pass" and record["termination"] != "harness_error"
        require(passed == (line["solved"] == "1"), "published grade")
        checks[uid] = (record, bool(line["warning"]), passed)
    require(sum(map(len, logs.values())) == len(checks) == 1070, "trial coverage")
    return checks


def rebuild(checks, published):
    data = defaultdict(lambda: defaultdict(list))
    for raw, warning, archive_pass in checks.values():
        success = archive_pass and (
            published or (not warning and raw["termination"] == "completed")
        )
        bill = raw["usage"]
        data[raw["task"]][raw["cell"]].append(
            (
                success,
                bill["usd"] - bill["usd_reserved"],
                raw["wall_ms"] / 1000,
                bill["requests"],
                bill["usd_reserved"],
            )
        )
    require(
        len(data) == 107
        and all(len(t) == 5 and all(len(v) == 2 for v in t.values()) for t in data.values()),
        "panel",
    )
    return data


def group(t):
    return t.rsplit("-", 1)[0]


def fold(t):
    return int.from_bytes(hashlib.sha256(group(t).encode()).digest(), "big") % 5


def enumerate_trials(task, first, choose):
    if not first:
        yield (), 1.0, False
        return
    for i, a in enumerate(task[first]):
        b = choose(a[2]) if not a[0] else None
        if not b:
            yield (a,), 0.5, False
        else:
            for j, y in enumerate(task[b]):
                if b == first and j == i:
                    continue
                yield (a, y), 0.5 if first == b else 0.25, b != first


def tally(task, rule):
    def continuation(seconds):
        if rule["threshold"] is None:
            return rule["second"]
        return rule["quick"] if seconds <= rule["threshold"] else rule["slow"]

    total = Counter()
    for runs, w, switch in enumerate_trials(task, rule["first"], continuation):
        success = int(bool(runs) and runs[-1][0])
        charge = sum(t[1] for t in runs)
        values = {
            "solved": success,
            "misses": 1 - success,
            "attempts": len(runs),
            "failed_attempts": len(runs) - success,
            "usd": charge,
            "on_misses": charge * (1 - success),
            "failed_usd": sum(t[1] for t in runs if not t[0]),
            "pending": sum(t[4] for t in runs),
            "unknown_pending": 0,
            "requests": sum(t[3] for t in runs),
            "seconds": sum(t[2] for t in runs),
            "first_failure": int(bool(runs) and not runs[0][0]),
            "recovered": int(len(runs) == 2) * success,
            "switched": int(switch),
        }
        total.update({k: w * value for k, value in values.items()})
    return total


def plans(train, penalty, rate, stored):
    agents = sorted(train[0])

    def cost(path):
        return sum(t[1] + rate * t[2] for t in path) + penalty * int(not path or not path[-1][0])

    def evaluate(order):
        if not order:
            return penalty
        total = 0
        for task in train:
            for seq, p, _ in enumerate_trials(
                task, order[0], lambda _: order[1] if len(order) == 2 else None
            ):
                total += p * cost(seq)
        return total / len(train)

    options = [(), *((k,) for k in agents), *itertools.product(agents, repeat=2)]
    comparable = {seq: round(evaluate(seq), 12) for seq in options}

    def best(choices):
        return min(choices, key=lambda t: (comparable[t], len(t), t))

    wins = {k: sum(x[0] for r in train for x in r[k]) for k in agents}
    price = {k: sum(x[1] for r in train for x in r[k]) for k in agents}
    top = sorted(agents, key=lambda k: (-wins[k], price[k], k))
    cheap = min(agents, key=price.get)
    orders = {
        "highest": (top[0],),
        "repeat": (top[0], top[0]),
        "escalate": tuple(top[:2]),
        "cheap_first": (cheap, next(k for k in top if k != cheap)),
        "single": best((k,) for k in agents),
        "fixed": best(options),
        "switch": best(s for s in options if len(s) == len(set(s))),
    }
    orders["duration"] = orders["fixed"]
    for name, seq in orders.items():
        rule = stored[name]
        require(seq == tuple(v for v in (rule["first"], rule["second"]) if v), name + " order")
        if name != "duration":
            require(rule["threshold"] is None, "unexpected condition")
    a = stored["duration"]["first"]
    errors = [t[2] for r in train for t in r[a] if not t[0]] if a else []
    if not errors:
        require(stored["duration"]["threshold"] is None, "unneeded threshold")
        return
    cut = statistics.median(errors)
    same(stored["duration"]["threshold"], cut)
    for which in ("quick", "slow"):
        values = {None: 0.0}
        for b in agents:
            joint = observed = mass = 0.0
            for task in train:
                for seq, w, _ in enumerate_trials(task, a, lambda _, b=b: b):
                    if len(seq) != 2:
                        continue
                    gain = cost(seq[:1]) - cost(seq)
                    joint += w * gain
                    if (seq[0][2] <= cut) == (which == "quick"):
                        observed += w * gain
                        mass += w
            values[b] = (observed + 8 * joint / (len(errors) / 2)) / (mass + 8)
        require(
            max(values, key=lambda k, values=values: round(values[k], 12))
            == stored["duration"][which],
            "incorrect time-conditioned action",
        )


def verify(checks, summary, details):
    n = 0
    for setting, report in summary["variants"].items():
        data = rebuild(checks, setting == "as_published")
        penalty = report["loss_usd"]
        rate = report["second_usd"]
        aggregate = defaultdict(Counter)
        delta = defaultdict(list)
        require(set(details[setting]) == set(data), "missing issue")
        for i, rules in enumerate(report["folds"]):
            plans([d for task, d in data.items() if fold(task) != i], penalty, rate, rules)
            for task, row in data.items():
                if fold(task) != i:
                    continue
                scores = {}
                for name, rule in rules.items():
                    t = tally(row, rule)
                    saved = details[setting][task][name]
                    require(saved.keys() == t.keys(), "metrics")
                    for key, v in t.items():
                        same(saved[key], v)
                    aggregate[name].update(t)
                    scores[name] = t["usd"] + rate * t["seconds"] + penalty * t["misses"]
                    n += 1
                delta[group(task)].append(scores["duration"] - scores["fixed"])
        for name, t in aggregate.items():
            actual = report["methods"][name]
            for k, v in t.items():
                same(actual[k], v)
            same(
                actual["loss_per_issue"],
                (t["usd"] + rate * t["seconds"] + penalty * t["misses"]) / 107,
            )
            same(actual["usd_per_solve"], t["usd"] / t["solved"] if t["solved"] else None)
            same(
                actual["recovery_rate"],
                t["recovered"] / t["first_failure"] if t["first_failure"] else None,
            )
        require(len(delta) == 64, "cluster count")
        rng = random.Random(31337)
        clusters = [delta[k] for k in sorted(delta)]
        same(sum(map(sum, clusters)) / 107, report["delta"]["difference"])
        sample = []
        for _ in range(5000):
            items = [clusters[int(rng.random() * len(clusters))] for _ in clusters]
            sample.append(sum(map(sum, items)) / sum(map(len, items)))
        sample.sort()
        for x, y in zip((sample[125], sample[4874]), report["delta"]["interval"], strict=True):
            same(x, y)
        print(setting, "five folds and eight policies verified", flush=True)
    require(n == 4280, "coverage")
    return n


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, default=HERE.parent / "work" / "december")
    path = parser.parse_args().data
    observations = rows(path)
    print(
        "Verified",
        len(observations),
        "trial IDs against their archived costs, times and grades",
        flush=True,
    )
    counted = verify(
        observations,
        json.loads((path / "swe.json").read_bytes()),
        json.loads((path / "swe-decisions.json").read_bytes()),
    )
    print(counted, "issue-policy records verified")
