"""Recount the fixed-budget boundary and branch experiment without candidate code."""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from . import verify_mbpp as prior
from .evidence import require, sha
from .verify_collective import accounting, load, natural
from .verify_fresh import RESULTS

PUBLIC = RESULTS / "offset-public.json.gz"
GRADE = RESULTS / "offset-grade.json.gz"
METHODS = ("bounds", "lexical")


def replay(info, plan, sizes):
    members = info["pools"][0]["members"]
    full = (1 << info["width"]) - 1
    queries = plan["calls"]
    observed, lengths = plan["outcomes"], plan["sizes"]
    require(
        set(queries) == observed.keys()
        and lengths.keys() == set(queries) | set(members)
        and all(natural(v) and v > 0 for v in lengths.values())
        and all(lengths[k] == sizes[k] for k in lengths.keys() & sizes.keys()),
        "different source inventory",
    )
    data = dict(info["values"])
    for k, record in observed.items():
        good, bad, invalid = record
        require(
            re.fullmatch(r"[a-f0-9]{64}", k)
            and natural(good)
            and natural(bad)
            and not good & bad
            and good | bad <= full
            and type(invalid) is bool
            and (not invalid or good == bad == 0)
            and data.setdefault(k, record) == record,
            "inconsistent observations",
        )
    calls = []
    decisions = {}
    require(set(plan["policies"]) == set(METHODS), "missing policy")
    route = prior.schedule({**info, "values": data}, lengths)
    for name in METHODS:
        p = plan["policies"][name]
        trials = p["trials"]
        attempted = [t[0] for t in trials]
        require(
            len(attempted) == len(set(attempted)) <= 8
            and set(attempted).isdisjoint([*members, info["initial"]])
            and all(t[1] in members and t[4] in (-1, 0, 1) for t in trials),
            "trial budget",
        )
        calls.extend(attempted)
        first = next((k for k in attempted if data[k][0] == full), None)
        require(first == p["direct"] and (not first or first == attempted[-1]), "direct stop")
        decisions[name + "-direct"] = first
        keys = members + attempted
        branch = p["branch"]
        expected = None if first else route(keys, "single")
        if expected is not None:
            require(branch and branch[:3] == expected and len(branch) == 4, "branch choice")
            require(data[branch[3]] == [full, 0, False], "failed branch")
            calls.append(branch[3])
        else:
            require(branch is None, "unexpected extra attempt")
        decisions[name] = first or (branch[3] if branch else None)
    require(calls == queries, "missing charge")
    require(sorted(set(decisions.values()) - {None}) == plan["nominees"], "nomination")
    return decisions


def verify(original, sizes, public, grade=None, earlier=None):
    require(
        sha(original) == public["pin"]["input"] == sizes["public"]
        and original["pin"]["panel"] == public["pin"]["panel"],
        "wrong experiment",
    )
    pools = {k: v["info"] for k, v in original["rows"].items() if v["info"]["pools"]}
    require(len(pools) == 63 and pools.keys() == public["rows"].keys(), "incomplete cohort")
    accounting(public["total"], [public["setup"], *(v["time"] for v in public["rows"].values())])
    if grade is not None:
        require(
            grade
            and grade["public"] == sha(public)
            and grade["pin"] == public["pin"]
            and grade["rows"].keys() == pools.keys()
            and earlier["public"] == sha(original),
            "different public decisions",
        )
        accounting(grade["total"], [grade["setup"], *(v["time"] for v in grade["rows"].values())])
    c = Counter()
    stats = defaultdict(Counter)
    wins = defaultdict(set)
    for k, info in pools.items():
        row = public["rows"][k]
        p = row["plan"]
        accounting(row["time"], row["times"])
        require(len(row["times"]) == len(p["calls"]), "query times")
        decisions = replay(info, p, sizes["rows"][k])
        c.update(
            tasks=1,
            queries=len(p["calls"]),
            different=len(p["outcomes"]),
            nominees=len(p["nominees"]),
        )
        accepted = set()
        if grade is not None:
            prev, g = earlier["rows"][k], grade["rows"][k]
            require(
                g["reserved"] == prev["reserved"] and len(g["runs"]) == 2 * bool(p["nominees"]),
                "repeat count",
            )
            accounting(g["time"], [g["reconstruction"]])
            c.update(reserve=g["reserved"], judgments=2 * len(p["nominees"]))
            full = 2 ** (info["width"] + g["reserved"]) - 1
            mask = 2 ** info["width"] - 1
            old = prev["runs"][0] if prev["runs"] else {}
            if g["runs"]:
                a, b = g["runs"]
                require(a == b and sorted(a) == p["nominees"], "missing repeated grade")
                require(
                    all(
                        natural(v) and v <= full and v & mask == mask and old.get(q, v) == v
                        for q, v in a.items()
                    ),
                    "different public or prior outcome",
                )
                accepted = {q for q, v in a.items() if v == full}
            solved = any(old.get(q) == full for q in info["owners"])
            group = info["pools"][0]
            for m in ("one", "single", "combined", "local"):
                if m in ("one", "single"):
                    entry = group["actions"][m]
                    choice = entry[3] if entry else None
                else:
                    search = group["searches"]["adaptive" if m == "combined" else m]
                    choice = search["selected"] if search["status"] == "proposed" else None
                    if not choice and m == "combined" and group["again"]:
                        choice = group["again"][3]
                if choice and old[choice] == full:
                    wins[m].add(k)
        for arm, choice in decisions.items():
            policy = p["policies"][arm.split("-")[0]]
            s = stats[arm]
            s.update(
                trials=len(policy["trials"]),
                proposed=bool(choice),
                no_fit=not choice,
                branches=bool(choice and not policy["direct"]),
            )
            if grade is None:
                continue
            ok = choice in accepted
            s.update(accepted=ok, rejected=bool(choice and not ok), missed=not ok)
            if ok:
                wins[arm].add(k)
                s.update(same_as_original=choice in info["owners"], no_passing_original=not solved)
                if not policy["direct"]:
                    a, b = policy["branch"][1:3]
                    s.update(used_failed_change=max(a, b) >= len(group["members"]))
    contrast = {}
    if grade is not None:
        for arm in (*stats, "single", "one", "local", "combined"):
            a, b = wins["bounds"], wins[arm]
            contrast[arm] = [len(a - b), len(b - a), len(a & b)]
    return {
        "counts": c,
        "methods": dict(stats),
        "bounds_only_other_only_both": contrast,
        "public": public["total"],
        "grade": grade["total"] if grade else None,
        "accepted_tasks": {arm: sorted(map(int, values)) for arm, values in wins.items()},
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--public", type=Path, default=PUBLIC)
    cli.add_argument("--grade", type=Path, default=GRADE)
    cli.add_argument("--before-grade", action="store_true")
    cli.add_argument("--rebuild", type=Path)
    opts = cli.parse_args()
    public = load(opts.public)
    if opts.public == PUBLIC:
        require(
            sha(public) == "09b845240a3839a9c8066271805d3fb464ac47fa5922266ee56a96c0c2beaa52",
            "public digest",
        )
    original = load(prior.PUBLIC)
    sizes = load(prior.SIZES)
    if opts.rebuild:
        from .offset_study import panel
        from .offset_study import replay as reconstruct

        for key, case, info in panel(opts.rebuild):
            reconstruct(case, info, public["rows"][key]["plan"])
    grade = None if opts.before_grade else load(opts.grade)
    old = None if opts.before_grade else load(prior.GRADE)
    if grade is not None:
        require(
            sha(old) == "a132426bbeaabe1967c5d881e6f54baf7c16548f77e4c2978218a12c6632cbc7",
            "prior grade digest",
        )
        if opts.grade == GRADE:
            require(
                sha(grade) == "cbdfebbba27f32ec9c787eb4a3b9182b759a056f1ac16d445530d29d907a785b",
                "grade digest",
            )
    print(json.dumps(verify(original, sizes, public, grade, old), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
