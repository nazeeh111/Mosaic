"""Recompute outcomes, switches, judge costs and issue-cluster intervals offline."""

from __future__ import annotations

import argparse
import json
import math
import random
from collections import Counter
from pathlib import Path
from statistics import fmean, median

from ..evidence import require, sha
from ..verify_fresh import read_gz
from .incidence import FROZEN, blocks, frozen, index, mask, support

GRADES = {
    "python_spring2026": "1c0f2f6b9f48fcd36d06b909a8fcfd6ecedab83503acf409216e9942b268c5b9",
    "multilingual_2026_07": "01b2b6b8a2a5d9a2325447b23b3233a79375593584ba03d9e4f27e0650a5b9b5",
}


def load(panel):
    rows, matrix = frozen(panel)
    path = (
        Path(__file__).resolve().parents[1] / "results" / ("variance-grades-" + panel + ".json.gz")
    )
    grade = read_gz(path)
    require(
        sha(grade) == GRADES[panel] and grade["selection"] == FROZEN[panel], "different outcomes"
    )
    require(set(rows) == set(grade["rows"]) and len(rows) == 240, "coverage")
    require(
        math.isclose(
            sum(a["weight"][0] / a["weight"][1] for a in grade["rows"].values()),
            grade["represented"],
        ),
        "configuration weighting",
    )
    return rows, matrix, grade


def outcomes(plan, grade):
    n = len(plan["patches"])
    runs = grade["runs"]
    require(len(runs) == 5 and {t[1] for t in runs} == {0, 1}, "mixed group")
    result = [set() for _ in range(n)]
    for j, ok, *cost in runs:
        require(all(x is None or math.isfinite(x) and x >= 0 for x in cost), "invalid cost")
        if j is not None:
            require(type(j) is int and 0 <= j < n, "unknown choice")
            result[j].add(ok)
        else:
            require(not ok, "unrepresented success")
    # On these two panels every occurrence of a displayed candidate agrees.
    require(all(len(o) == 1 for o in result), "inconsistent candidate result")
    return [next(iter(o)) for o in result]


def values(plan, grade, truth):
    base = fmean(t[1] for t in grade["runs"])
    scores = {"base": base, "displayed": fmean(truth)}
    scores.update({name: truth[o[0]] for name, o in plan["orders"].items()})
    for name, gain in grade["heuristics"].items():
        scores[name] = base + gain
    require(
        math.isclose(
            scores["random"], fmean(t[1] for t in grade["runs"] if t[0] is not None), abs_tol=1e-10
        ),
        "eligible baseline",
    )
    for name, (choice, _) in grade["judges"].items():
        require(
            choice is None or type(choice) is int and 0 <= choice < len(truth),
            "unknown judge choice",
        )
        scores[name] = base if choice is None else truth[choice]
    for name in ("gpt", "claude"):
        scores[name + "_both"] = (scores[name] + scores[name + ".perm"]) / 2
    require(all(-1e-9 <= v <= 1 + 1e-9 for v in scores.values()), "invalid outcome")
    return scores


def failed_only(tasks, rows, matrix, truth):
    """Outcome-dependent diagnostic. Mask the evidence from all successful references."""
    for task, keys in tasks.items():
        parts = blocks(keys, rows)
        failed = mask([j for k in keys for j, ok in zip(parts[k], truth[k], strict=True) if not ok])
        for k in keys:
            group = parts[k]
            s = support(matrix[task], group, failed & ~mask(group))
            t = rows[k]["scores"]["own"]
            j = min(range(len(group)), key=lambda j: (-s[j], -t[j], j))
            yield k, truth[k][j]


def interval(samples, draws=10000):
    """Inputs are (numerator, denominator) pairs for entire issues."""
    rng = random.Random(0)
    n = len(samples)
    vals = []
    for _ in range(draws):
        a = b = 0
        for _ in range(n):
            x, y = rng.choice(samples)
            a += x
            b += y
        vals.append(a / b)
    vals.sort()
    return [round(x * 100, 4) for x in (vals[draws // 40], vals[-1 - draws // 40])]


def comparison(tasks, scores, method="peer", reference="own"):
    diffs = {key: s[method] - s[reference] for key, s in scores.items()}
    grouped = [(sum(diffs[k] for k in tasks[t]), len(tasks[t])) for t in sorted(tasks)]
    return {
        "positive": sum(d > 1e-9 for d in diffs.values()),
        "negative": sum(d < -1e-9 for d in diffs.values()),
        "delta_pp": round(100 * fmean(diffs.values()), 4),
        "interval_pp": interval(grouped),
    }


def costs(items):
    known = [v for v in items if v is not None]
    require(all(math.isfinite(v) and v >= 0 for v in known), "measurement")
    return {
        "total_known": round(math.fsum(known), 6),
        "measured": len(known),
        "missing": len(items) - len(known),
    }


def charges(batches):
    runs = [r for batch in batches for r in batch]
    return {
        "attempts": len(runs),
        "usd": costs([r[2] for r in runs]),
        "tokens": costs([r[3] for r in runs]),
        "serial_seconds": costs([r[4] for r in runs]),
        "sum_complete_parallel_maxima": costs(
            [
                None if any(r[4] is None for r in batch) else max(r[4] for r in batch)
                for batch in batches
            ]
        ),
    }


def timing(panel, rows, count):
    path = Path(__file__).resolve().parents[1] / "results" / "variance-timing.jsonl"
    require(
        sha(path.read_bytes())
        == "f56f509745477a151e211d7b185aced9fd17f6a78b08c0c3948bc85420baf126",
        "different timing",
    )
    records = {r["batch"]: r for r in map(json.loads, path.read_bytes().splitlines())}
    run = records[panel]
    require(
        set(records) == set(GRADES)
        and len(run["issues"]) == count
        and run["choices"] == sha({k: r["orders"]["peer"] for k, r in rows.items()}),
        "timed selections",
    )
    middle = []
    for total, start, column in zip(
        run["total"], run["load"], zip(*run["issues"], strict=True), strict=True
    ):
        require(
            all(math.isfinite(x) and x >= 0 for x in [total, start, *column])
            and start + sum(column) <= total + 0.0001,
            "impossible timing",
        )
        middle.append(round(median(column), 6))
    return {"batch_wall_cpu": run["total"], "median_issue_wall_cpu": middle}


def inspect(panel):
    rows, matrix, grade = load(panel)
    data = grade["rows"]
    tasks = index(rows)
    truth = {k: outcomes(rows[k], g) for k, g in data.items()}
    scores = {k: values(rows[k], g, truth[k]) for k, g in data.items()}
    for k, v in failed_only(tasks, rows, matrix, truth):
        scores[k]["only_failed"] = v
    totals = {}
    for method in next(iter(scores.values())):
        weighted = math.fsum(
            (g["weight"][0] / g["weight"][1]) * (scores[k][method] - scores[k]["base"])
            for k, g in data.items()
        )
        count = math.fsum(s[method] for s in scores.values())
        totals[method] = [
            round(count, 4),
            round(len(rows) - count, 4),
            round(100 * count / len(rows), 3),
            round(100 * weighted / (grade["gap_fifths"] / 5), 3),
        ]
    judge = {}
    for name in next(iter(data.values()))["judges"]:
        entries = [v["judges"][name] for v in data.values()]
        judge[name] = {
            "invalid": sum(i is None for i, _ in entries),
            "usd": costs([c for i, c in entries]),
        }
    single = [g["runs"] for g in data.values()]
    per_issue = [[r for k in keys for r in data[k]["runs"]] for keys in tasks.values()]
    repeated = [batch for batch in per_issue for _ in range(len(batch) // 5)]
    progression = {}
    for method in ("peer", "own", "lines"):
        ranks = Counter(
            next((j for j, i in enumerate(q["orders"][method], 1) if truth[k][i]), 0)
            for k, q in rows.items()
        )
        progression[method] = [ranks[i] for i in range(6)]
    return {
        "groups": len(rows),
        "issues": len(tasks),
        "no_peer": sum(len(g) == 1 for g in tasks.values()),
        "omitted_runs": sum(r[0] is None for b in single for r in b),
        "displayed": sum(map(len, truth.values())),
        "clipped": sum(len(g["clipped"]) for g in data.values()),
        "population": [grade[k] for k in ("population", "flaky", "represented")],
        "methods_pass_miss_pct_weighted_gap": totals,
        "peer_vs_own": comparison(tasks, scores),
        "peer_vs_sonnet_both": comparison(tasks, scores, reference="claude_both"),
        "lines_vs_own": comparison(tasks, scores, method="lines"),
        "first_pass_rank_from_zero_if_none": progression,
        "per_group": charges(single),
        "per_issue": charges(per_issue),
        "independent_procurement": charges(repeated),
        "judges": judge,
        "timing": timing(panel, rows, len(tasks)),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--json", action="store_true")
    args = p.parse_args()
    for panel in GRADES:
        r = inspect(panel)
        if args.json:
            print(json.dumps({"panel": panel, **r}, sort_keys=True), flush=True)
            continue
        print(f"\n{panel}   {r['groups']} groups on {r['issues']} issues")
        print(f"{'First choice':<20}{'Passed':>9}{'Missed':>9}{'Pass %':>9}{'Gap %':>9}")
        for name, values_ in sorted(r["methods_pass_miss_pct_weighted_gap"].items()):
            print(name.ljust(20) + "".join(f"{v:9.2f}" for v in values_))
        comp = r["peer_vs_own"]
        print(
            f"Peer vs own   +{comp['positive']} / -{comp['negative']}   "
            f"{comp['delta_pp']:+.2f} points   95% interval {comp['interval_pp']}"
        )
        print(f"Pool costs   {r['per_group']['usd']}")
