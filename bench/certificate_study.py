"""Compare methods of certifying a failed search on identical measured programs."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import itertools
import json
import subprocess
import time
from collections import Counter, defaultdict
from pathlib import Path

from mosaic.diagnosis import refine

from .probes import NAMES
from .verify_transfer import RESULTS, digest, require, rows

EXPERIENCE = "cbb6a92add20c71500e549ac84c492355465b6ea"
SHA = "80347de9149a804af8baec388f47aefce5ef24a62351952a849857be3d782df3"
RULES = {
    "original": {"compact": False, "match": False},
    "compact": {"compact": True, "match": False},
    "both": {"compact": True, "match": True},
}


def primary():
    for name in ("production", "transfer"):
        for episode in rows(RESULTS / (name + ".jsonl")):
            case = episode["instance"].rsplit("-", 1)[1]
            count = len(NAMES[case])
            for arm, trial in episode["methods"].items():
                queries = [episode["probes"][idx] for idx in trial["trace"]]
                require(queries[0]["tree"] == episode["base"], "base must come first")
                table = {i: q["bits"] for i, q in enumerate(queries)}
                yield case, arm, table, count, range(1, (1 << count) - 1)


def controlled(file):
    if file:
        data = Path(file).read_bytes()
    else:
        data = subprocess.check_output(
            ["git", "show", EXPERIENCE + ":bench/results/experience.jsonl.gz"], cwd=RESULTS
        )
    require(hashlib.sha256(data).hexdigest() == SHA, "changed experiment")
    episodes = gzip.decompress(data).splitlines()
    require(len(episodes) == 216, "missing episodes")
    for raw in episodes:
        item = json.loads(raw)
        require(len(item["decisions"]) == 10, "missing competitor")
        for arm, r in item["decisions"].items():
            table = dict(r["trace"])
            require(len(table) == len(r["trace"]) and 0 in table, "duplicate or missing input")
            yield (
                item["kernel"],
                [item["seed"], arm],
                table,
                48,
                [4095 << offset for offset in range(0, 48, 12)],
            )


def minimum(table, n):
    """Independent exhaustive check over the complete data, by increasing size."""
    outcomes = set(table.values())
    if (1 << n) - 1 in outcomes:
        return 0
    for size in range(1, n + 1):
        for indices in itertools.combinations(range(n), size):
            mask = sum(1 << i for i in indices)
            if all(mask & ~v for v in outcomes):
                return size
    raise ValueError("no conflict")


def replay(table, n, size, early, version):
    target = (1 << n) - 1
    late = target ^ early
    names = list(range(n))
    skipped = {m: late for m, v in table.items() if m and v & early != early and late}
    upper = {m: v | skipped.get(m, 0) for m, v in table.items()}
    require(
        {m for m, v in upper.items() if v == target}
        == {m for m, v in table.items() if v == target},
        "selection",
    )
    requests = []
    core = None
    witness = None
    proved = None
    cpu, wall = time.process_time(), time.monotonic()
    if size:
        while True:
            report, query = refine(upper, skipped, names, False, **RULES[version])
            if not query:
                break
            key, reason = query
            require(key in skipped, "redundant measurement")
            requests.append((key, reason))
            del skipped[key]
            upper[key] = table[key]
    cpu, wall = time.process_time() - cpu, time.monotonic() - wall
    if size:
        witness = report["witness"]
        best = min(table, key=lambda m: (-table[m].bit_count(), m.bit_count(), m))
        require(witness == best and witness not in skipped, "nearest tree")
        core = sum(1 << i for i in report["incompatible"])
        require(all(core & ~v for v in upper.values()), "possible pass")
        require(set(report["drop_witnesses"]) == set(report["incompatible"]), "omitted check")
        for i, key in report["drop_witnesses"].items():
            measured = upper[key] & ~skipped.get(key, 0)
            require(not (core ^ (1 << i)) & ~measured, "guessed witness")
        proved = report["core_minimum_cardinality"]
        require(not proved or core.bit_count() == size, "false minimum")
    batches = len(table) - len(skipped) if late else 0
    return {
        "batches": batches,
        "commands": batches * late.bit_count(),
        "witness_queries": sum(reason == "witness" for _, reason in requests),
        "core_queries": sum(reason == "core" for _, reason in requests),
        "unproved": int(proved is False),
        "suboptimal": int(core is not None and core.bit_count() != size),
        "cpu": cpu,
        "wall": wall,
    }, [requests, witness, core, proved]


def measure(stream, complete=False):
    totals = defaultdict(Counter)
    cases = defaultdict(Counter)
    decisions = []
    first = None
    for case, arm, table, n, splits in stream:
        size = minimum(table, n)
        for early in [(1 << n) - 1] if complete else splits:
            group = "single" if early.bit_count() == 1 else "multiple"
            charges = {
                "runs": 1,
                "solves": int(not size),
                "misses": int(bool(size)),
                "trees": len(table),
                "eager_batches": len(table) * int(not complete),
                "eager_commands": len(table) * (n - early.bit_count()),
            }
            trace = []
            for rule in RULES:
                counts, action = replay(table, n, size, early, rule)
                charges.update({rule + "_" + k: v for k, v in counts.items()})
                trace.append(action)
            saved = charges["original_commands"] - charges["both_commands"]
            charges.update(fewer=int(saved > 0), more=int(saved < 0), equal=int(saved == 0))
            for label in ("all", group):
                totals[label].update(charges)
            cases[case].update(charges)
            if saved and not first:
                first = [case, arm, early, saved, trace]
            decisions.append([case, arm, early, trace])
    return {
        "totals": dict(totals),
        "by_case": dict(cases),
        "first_difference": first,
        "decisions": digest(decisions),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", type=Path, help="frozen experience.jsonl.gz")
    parser.add_argument("--out", type=Path, required=True)
    opts = parser.parse_args()
    result = {}
    for label, cases in (
        ("issues", primary()),
        ("complete", controlled(opts.file)),
        ("partial", controlled(opts.file)),
    ):
        result[label] = measure(cases, label == "complete")
        print(label, result[label]["totals"]["all"], flush=True)
        print("first", str(result[label]["first_difference"])[:480], flush=True)
    with opts.out.open("x") as f:
        json.dump(result, f, sort_keys=True, indent=2)
        f.write("\n")


if __name__ == "__main__":
    main()
