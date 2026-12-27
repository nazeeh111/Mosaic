"""Cross-fitted, paired policy evaluation on third-party run records.

No agent text, test fixtures or commands are read or executed. See PORTFOLIO.md.
"""

from __future__ import annotations

import csv
import hashlib
import io
import math
import random
import statistics
import time
import zipfile
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass

from mosaic.portfolio import Plan, Trial, plan
from mosaic.workspace import digest

from .sources import DATA, source
from .study import atomic

URL = "https://github.com/garrytan/g-harness-evals/releases/download/all-runs-v1/g-harness-evals-all-runs-v1.zip"
HASH = "dcdbe6b8d0c0ab38470b16cdee08bc56bc18da3790f380ecf676bf88bfaa0c6a"
CSV = "566385a2b6486ddf4615bc25704403b887417316e40b483b680bdafa73a314c0"
PANELS = {
    "swe": (107, 5, 2),
    "terminal": (52, 35, 3),
    "neon": (52, 4, 2),
    "astra": (52, 4, 3),
}
VARIANTS = {
    "main": (10.0, 0.002),
    "as_published": (10.0, 0.002),
    "loss_2": (2.0, 0.002),
    "loss_50": (50.0, 0.002),
    "ignore_time": (10.0, 0.0),
}


@dataclass(frozen=True)
class Event(Trial):
    requests: int
    pending: float
    unknown_pending: bool


def repository(panel, key):
    return key.rsplit("-", 1)[0] if panel == "swe" else key


def fold(name):
    return int(hashlib.sha256(name.encode("utf-8")).hexdigest(), 16) % 5


def inputs():
    data = source(URL, HASH, DATA / "december" / "all-runs.zip")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        payload = z.read("g-harness-evals-all-runs-v1/runs.csv")
    if digest(payload) != CSV:
        raise ValueError("wrong trial file")
    tables = {p: defaultdict(lambda: defaultdict(dict)) for p in PANELS}
    meta = {p: {"setups": {}, "counts": Counter()} for p in PANELS}
    for r in csv.DictReader(io.StringIO(payload.decode())):
        if r["counted"] != "1":
            continue
        study = r["study"]
        name = r["setup"]
        if study == "2026-11-16-frontier-shootout":
            panel = "swe" if name.startswith("swe-") else "terminal"
        elif study == "2026-12-gemini-neon-scoreboard":
            panel = "neon"
        elif study == "2026-12-gpt-6.3-astra-scoreboard":
            panel = "astra"
        else:
            continue
        info = meta[panel]
        counts = info["counts"]
        if panel == "astra" and name == "astra-codex":
            if "fallback" not in r["warning"]:
                raise ValueError("check Codex fallback warning")
            counts["excluded_fallback"] += 1
            continue
        setup = (r["model"], r["harness"])
        if info["setups"].setdefault(name, setup) != setup:
            raise ValueError("non-unique setup")
        by_trial = tables[panel][r["task"]][name]
        number = int(r["attempt"])
        if number in by_trial or r["solved"] not in ("", "0", "1"):
            raise ValueError("duplicate attempt or invalid result")
        by_trial[number] = r
        counts["runs"] += 1
        counts["unscored"] += int(r["solved"] == "")
        counts["timeout"] += int(r["ended"] == "timeout")
        counts["warnings"] += bool(r["warning"])
        counts["unknown_pending"] += not r["cost_held_usd"]
    for panel, (n, k, m) in PANELS.items():
        if (len(tables[panel]), len(meta[panel]["setups"])) != (n, k):
            raise ValueError("panel shape changed")
        for row in tables[panel].values():
            if set(row) != set(meta[panel]["setups"]) or any(
                set(d) != set(range(1, m + 1)) for d in row.values()
            ):
                raise ValueError("incomplete attempt block")
    if meta["astra"]["counts"]["excluded_fallback"] != 156:
        raise ValueError("unexpected fallback cohort")
    return tables, meta


def event(record, published):
    ok = record["solved"] == "1" and (
        published or (record["ended"] == "completed" and not record["warning"])
    )
    e = Event(
        ok,
        float(record["cost_usd"]),
        float(record["seconds"]),
        int(record["requests"]),
        float(record["cost_held_usd"] or 0),
        not record["cost_held_usd"],
    )
    if e.requests < 0 or e.pending < 0 or not math.isfinite(e.pending):
        raise ValueError("invalid requests or reservation")
    return e


def policies(rows, loss, rate):
    names = sorted(rows[0])

    def means(k):
        all_rows = [v for row in rows for v in row[k]]
        return (
            statistics.mean(t.passed for t in all_rows),
            statistics.mean(t.usd for t in all_rows),
            statistics.mean(t.seconds for t in all_rows),
        )

    stats = {a: means(a) for a in names}
    top = sorted(names, key=lambda k: (-stats[k][0], stats[k][1], k))
    cheap = min(names, key=lambda k: (stats[k][1], k))
    one = min(
        names, key=lambda k: (round(stats[k][1] + rate * stats[k][2] - loss * stats[k][0], 12), k)
    )
    start = time.perf_counter()
    fitted = plan(rows, names, loss_usd=loss, second_usd=rate)
    return {
        "highest": Plan(top[0]),
        "repeat": Plan(top[0], top[0]),
        "escalate": Plan(top[0], top[1]),
        "cheap_first": Plan(cheap, next(k for k in top if k != cheap)),
        "single": Plan(one),
        **fitted,
    }, time.perf_counter() - start


def observe(actions, row):
    """Integrate exactly over all legal first and second draws."""
    stats = Counter()

    def record(runs, prob):
        solved = bool(runs and runs[-1].passed)
        cost = sum(e.usd for e in runs)
        stats.update(
            {
                "solved": prob * solved,
                "misses": prob * (not solved),
                "attempts": prob * len(runs),
                "failed_attempts": prob * (len(runs) - solved),
                "usd": prob * cost,
                "on_misses": prob * cost * (not solved),
                "failed_usd": prob * sum(e.usd for e in runs if not e.passed),
                "pending": prob * sum(e.pending for e in runs),
                "unknown_pending": prob * sum(e.unknown_pending for e in runs),
                "requests": prob * sum(e.requests for e in runs),
                "seconds": prob * sum(e.seconds for e in runs),
                "first_failure": prob * bool(runs and not runs[0].passed),
                "recovered": prob * (len(runs) == 2 and solved),
                "switched": prob
                * (len(runs) == 2 and actions.after_failure(runs[0].seconds) != actions.first),
            }
        )

    if actions.first is None:
        record([], 1.0)
        return stats
    a = actions.first
    for j, x in enumerate(row[a]):
        p = 1 / len(row[a])
        b = None if x.passed else actions.after_failure(x.seconds)
        if not b:
            record([x], p)
            continue
        remaining = [z for i, z in enumerate(row[b]) if a != b or i != j]
        if not remaining:
            raise ValueError("a trial cannot retry itself")
        for y in remaining:
            record([x, y], p / len(remaining))
    return stats


def summarize(records, loss, rate):
    ans = Counter()
    for observation in records:
        ans.update(observation)
    n = ans["solved"] + ans["misses"]
    ans["loss_per_issue"] = (ans["usd"] + ans["seconds"] * rate + loss * ans["misses"]) / n
    return {
        **ans,
        "usd_per_solve": ans["usd"] / ans["solved"] if ans["solved"] else None,
        "recovery_rate": ans["recovered"] / ans["first_failure"] if ans["first_failure"] else None,
    }


def interval(panel, answers, loss, rate, alternative="duration", reference="fixed"):
    clusters = defaultdict(list)
    for key, cases in answers.items():
        a, b = cases[alternative], cases[reference]

        def score(r):
            return r["usd"] + rate * r["seconds"] + loss * r["misses"]

        clusters[repository(panel, key)].append(score(a) - score(b))
    groups = [(sum(v), len(v)) for _, v in sorted(clusters.items())]
    rng = random.Random(31337)
    draws = []
    for _ in range(5000):
        sample = rng.choices(groups, k=len(groups))
        draws.append(sum(v[0] for v in sample) / sum(v[1] for v in sample))
    draws.sort()
    return {
        "difference": sum(v[0] for v in groups) / len(answers),
        "interval": [draws[125], draws[4874]],
        "groups": len(groups),
    }


def study(panel, raw, variant):
    loss, rate = VARIANTS[variant]
    data = {
        task: {
            a: [event(source[j], variant == "as_published") for j in sorted(source)]
            for a, source in arms.items()
        }
        for task, arms in sorted(raw.items())
    }
    answers = {}
    folds = []
    timings = []
    for i in range(5):
        train = [r for k, r in data.items() if fold(repository(panel, k)) != i]
        rules, duration = policies(train, loss, rate)
        timings.append(duration)
        folds.append({name: asdict(p) for name, p in rules.items()})
        for key, row in data.items():
            if fold(repository(panel, key)) == i:
                answers[key] = {name: observe(p, row) for name, p in rules.items()}
    if set(answers) != set(data):
        raise ValueError("missing test cases")
    summary = {
        "folds": folds,
        "loss_usd": loss,
        "second_usd": rate,
        "decisions": digest(answers),
        "fit_seconds": timings,
        "delta": interval(panel, answers, loss, rate),
        "methods": {
            name: summarize([s[name] for s in answers.values()], loss, rate) for name in folds[0]
        },
    }
    if variant == "main":
        summary["singles"] = {
            name: summarize([observe(Plan(name), row) for row in data.values()], loss, rate)
            for name in sorted(next(iter(data.values())))
        }
    return summary, answers


def main():
    data, meta = inputs()
    out = DATA / "december"
    for key, raw in data.items():
        summary = meta[key]
        summary["tasks"] = len(raw)
        summary["variants"] = {}
        detail = {}
        for variant in VARIANTS:
            report, decisions = study(key, raw, variant)
            summary["variants"][variant] = report
            detail[variant] = decisions
            print(key, variant, report["delta"], flush=True)
        atomic(out / (key + "-decisions.json"), detail)
        atomic(out / (key + ".json"), summary)


if __name__ == "__main__":
    main()
