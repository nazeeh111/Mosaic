"""Recount the loop study against the original pre-existing decisions, without programs."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from .evidence import require, sha
from .verify_collective import DATA, METHODS, accounting, cost, natural
from .verify_fresh import RESULTS, read_gz, write

PUBLIC = RESULTS / "loop-search.json.gz"
GRADE = RESULTS / "loop-grade.json.gz"
EXTRA = RESULTS / "loop-extra.json.gz"
DIGESTS = (
    "322a0990991b1a8d313e4cc647d4fab069f3f9baa6feef9072a8ff2abc89067d",
    "6eeb9e422c91286ca3d1e101e3eee424860aee3ad7310b90a7a8f84e780274fc",
    "f3efb5c5a6a324889a925f603069b1a8ff6e6cebc6c59f7ed9f32d1b41a37e5b",
)
ARMS = ("lift", "splice", "retime", "tune", "combine")
ARCHIVES = {
    "development": "65b8e41062ed8f7296b0fc143e0ac33d0fa050d5bb79d282558b4e3f33ab6c57",
    "transfer": "8d17538c0d6cd0fb5f7d3c1cc52fdebb7e48afbac701faba48572d85b0aa0f07",
}


def roster():
    """Select by observed failures only. Do not use the reserved grade for eligibility."""
    for part, expected in ARCHIVES.items():
        public = read_gz(RESULTS / f"collective-{part}-public.json.gz")
        require(sha(public) == expected, "archive")
        for r in public["cases"]:
            if all(r["values"][i][0] != (1 << r["width"]) - 1 for i, _ in r["inputs"]):
                yield str(r["id"]), r


def observation(value, mask):
    passed, errors, invalid = value
    require(
        natural(passed)
        and natural(errors)
        and not passed & errors
        and (passed | errors) <= mask
        and type(invalid) is bool
        and (not invalid or not (passed | errors)),
        "verdict",
    )
    return passed


def assess(record, row, g, extra):
    target = (1 << record["width"]) - 1
    pool = {record["keys"][i]: record["values"][i][0] for i, _ in record["inputs"]}
    programs = row["values"]
    plans = row["plans"]
    require(
        pool.keys().isdisjoint(programs) and set(plans) == set(ARMS),
        "repeated input or missing rule",
    )
    first, repeat = g["checks"]
    require(
        first == repeat and first.keys() == programs.keys() and 24 <= g["extra"] <= 128,
        "grade coverage",
    )
    full = (1 << (g["extra"] + record["width"])) - 1
    for key, rec in programs.items():
        public = observation(rec["answer"], target)
        cost(rec["cost"])
        require(
            observation(first[key], full) & target == public
            and first[key][1] & target == rec["answer"][1]
            and first[key][2] == rec["answer"][2],
            "changed results",
        )
    tried = set()
    winners = set()
    counts = {}
    for arm, plan in plans.items():
        qs = plan["proposals"]
        ids = [k for _, k in qs]
        require(len(ids) == len(set(ids)) <= 8, "proposal budget")
        for site, k in qs:
            require(site[1] in pool and k in programs, "unknown source")
            if arm in ("combine", "splice"):
                require(site[2] in pool and site[1] != site[2], "provider")
        tried.update(ids)
        hits = [k for k in ids if programs[k]["answer"][0] == target]
        require(
            hits == ([plan["winner"]] if plan["winner"] else []) and (not hits or hits == ids[-1:]),
            "decision",
        )
        success = int(bool(hits) and first[hits[0]][0] == full)
        if success:
            winners.add(hits[0])
        counts[arm] = Counter(
            attempts=len(ids),
            abstained=int(not ids),
            accepted=success,
            misses=1 - success,
            rejected=len(hits) - success,
            **cost(plan["time"]),
        )
    require(tried == programs.keys(), "untallied programs")
    require((extra is not None) == bool(winners), "different follow-up")
    if extra:
        archive = extra["archive"]
        require((1 << archive["n"]) - 1 == full, "archive length")
        for name in ("archive", "extra"):
            check = extra[name]
            a, b = check["results"]
            cap = (1 << check["n"]) - 1
            require(
                a == b
                and a.keys() == pool.keys() | programs.keys()
                and all(natural(v) and v <= cap for v in a.values()),
                "repeat",
            )
            require(all(a[h] == cap for h in winners), "follow-up failed")
        official = archive["results"][0]
        require(
            all(official[k] == v[0] for k, v in first.items())
            and all(official[k] & target == v for k, v in pool.items()),
            "separate grade",
        )
        if "numeric" in extra:
            require(
                extra["numeric"].keys() == official.keys()
                and all(natural(v) and v <= full for v in extra["numeric"].values()),
                "numeric diagnostic",
            )
    return counts, winners


def verify(public, grade, extra, *, sealed=True):
    if sealed:
        require(tuple(map(sha, (public, grade, extra))) == DIGESTS, "record changed")
    require(
        grade["public"] == extra["public"] == sha(public)
        and public["pin"] == grade["pin"]
        and public["pin"]["budget"] == 8
        and public["pin"]["data"] == DATA,
        "identity",
    )
    tasks = dict(roster())
    require(
        tasks.keys() == public["rows"].keys() == grade["rows"].keys()
        and extra["rows"].keys() <= tasks.keys(),
        "eligibility",
    )
    report = {}
    for label, r in (("search", public), ("grade", grade), ("extra", extra)):
        accounting(r["total"], [r["setup"], *[x["time"] for x in r["rows"].values()]])
        report[label] = r["total"]
    counts = Counter()
    rule = {m: Counter() for m in ARMS}
    prior = {m: Counter() for m in METHODS}
    for key, record in tasks.items():
        require(
            set(record["plans"]) == set(METHODS)
            and set(record["pools"][4]) == {i for i, _ in record["inputs"]},
            "prior plans",
        )
        for method, plans in record["plans"].items():
            attempts, choice, _, _, seconds = plans[4]
            require(
                len(attempts) <= 8
                and all(
                    record["values"][i][0] != (1 << record["width"]) - 1
                    for i in [choice, *attempts]
                ),
                "prior solution",
            )
            prior[method].update(attempts=len(attempts), misses=1, wall=seconds)
        row = public["rows"][key]
        g = grade["rows"][key]
        further = extra["rows"].get(key)
        stats, won = assess(record, row, g, further)
        for arm, summary in stats.items():
            rule[arm].update(summary)
        if further:
            counts["fresh"] += further["extra"]["n"]
            counts["extra_checks"] += further["extra"]["n"] * len(further["extra"]["results"][0])
            if "numeric" in further:
                perfect = (1 << further["archive"]["n"]) - 1
                for arm, plan in row["plans"].items():
                    rule[arm]["numeric"] += sum(
                        further["numeric"][h] == perfect for _, h in plan["proposals"]
                    )
        counts.update(
            pools=1,
            inputs=len(record["inputs"]),
            prior_requests=sum(len(x[4][0]) for x in record["plans"].values()),
            solved=int(bool(won)),
            programs=len(row["values"]),
            checks=len(row["values"]) * (record["width"] + g["extra"]),
        )
    return {**report, "counts": counts, "methods": rule, "earlier": prior}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pack", type=Path)
    p.add_argument("--public", type=Path, default=PUBLIC)
    p.add_argument("--grade", type=Path, default=GRADE)
    p.add_argument("--extra", type=Path, default=EXTRA)
    a = p.parse_args()
    public = read_gz(a.public)
    if a.pack:
        g, x = read_gz(a.pack / GRADE.name), read_gz(a.pack / EXTRA.name)
        verify(public, g, x)
        for name, data in ((GRADE, g), (EXTRA, x)):
            if not name.exists():
                write(name, data)
    result = verify(public, read_gz(a.grade), read_gz(a.extra), sealed=a.public == PUBLIC)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
