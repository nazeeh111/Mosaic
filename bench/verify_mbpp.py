"""Independent MBPP+ recount. No candidate source or model is needed to grade the records."""

from __future__ import annotations

import argparse
import itertools
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from .evidence import require, sha
from .verify_collective import accounting, cost, load, natural
from .verify_fresh import RESULTS
from .verify_switch import WEIGHT, partitions

PUBLIC = RESULTS / "mbpp-public.json.gz"
GRADE = RESULTS / "mbpp-grade.json.gz"
SIZES = RESULTS / "mbpp-sizes.json.gz"
SWITCHES = ("single", "basic", "double", "one", "constant")
SEARCHES = ("adaptive", "evolve", "compose", "local")


def sizes(root, folder, public):
    """Optional static size check before grading. Read only the public outcomes."""
    from .mbpp_inputs import inventory
    from .mbpp_study import replay
    from .verify_fresh import write

    cases, _ = inventory(root)
    require(sha(cases) == public["pin"]["panel"], "panel")
    table = {}
    for case in cases:
        idx = str(case["n"])
        ref = public["rows"][idx]

        def lookup(text, ref=ref):
            return ref["info"]["values"][sha({"unit.py": text})]

        decision, programs, nominees = replay(case, lookup)
        require(
            decision == ref["info"] and nominees == set(ref["nominees"]), "different public search"
        )
        table[idx] = {k: len(t["unit.py"].encode()) for k, t in programs.items()}
    target = folder / SIZES.name
    record = {"public": sha(public), "rows": table}
    if not target.exists():
        write(target, record)
    require(load(target) == record, "sizes")
    print(sha(record), flush=True)


def schedule(info, lengths):
    """Enumerate every fitting pair by set membership and rank them independently."""
    w = info["width"]
    rows = info["values"]
    all_tests = set(range(w))
    simple = {int(i): k for i, k in info["probes"].items()}
    require(
        len(simple) in (11, 12, 13) and set(simple) == set(range(-len(simple), 0)), "control roster"
    )
    passes = {k: {i for i in all_tests if v[0] >> i & 1} for k, v in rows.items()}
    cuts = list(partitions(info["columns"], w))
    basic = list(partitions(info["columns"], w, True))

    def replay(keys, method):
        proposals = dict(enumerate(keys))
        pairs = [(proposals, proposals)]
        if method == "one":
            pairs = [(simple, proposals), (proposals, simple)]
        if method == "constant":
            pairs = [(simple, simple)]
        best = None
        groups = basic if method == "basic" else cuts
        for terms, yes, no in groups:
            if method == "single" and len(terms) != 1:
                continue
            weight = sum(WEIGHT[info["columns"][i][0][0]] for i, sign in terms)
            for left, right in pairs:
                for a, p in left.items():
                    if not yes <= passes[p]:
                        continue
                    for b, q in right.items():
                        if not no <= passes[q]:
                            continue
                        price = (
                            len(terms),
                            weight,
                            -len(passes[p]) - len(passes[q]),
                            rows[p][1].bit_count() + rows[q][1].bit_count(),
                            lengths[p] + lengths[q],
                            terms,
                            p,
                            q,
                        )
                        if not best or price < best[0]:
                            best = price, [[list(t) for t in terms], a, b]
        if best is not None:
            return best[1]

    return replay


def check_decisions(data, lengths):
    info = data["info"]
    w = info["width"]
    full = 2**w - 1
    values = info["values"]
    require(
        3 <= info["base_count"] == w - 8 and values.keys() == lengths.keys() == set(data["calls"]),
        "source inventory",
    )
    for key, (score, crashes, invalid) in values.items():
        require(
            re.fullmatch("[0-9a-f]{64}", key)
            and natural(score)
            and natural(crashes)
            and score | crashes <= full
            and not score & crashes
            and type(invalid) is bool
            and (not invalid or score == crashes == 0)
            and natural(lengths[key]),
            "verdict",
        )
    start = info["initial"]
    owners = info["owners"]
    require(len(owners) >= 2 and all(owners.values()), "originals")
    admitted = [k for k in owners if values[k][0] == full]
    failures = sorted(set(owners) - set(admitted) - {start})
    target = set(admitted)
    expected = []
    if len(failures) >= 2 and values[start][0] != full:
        expected = [failures, *map(list, itertools.combinations(failures, 2))]
    require([p["members"] for p in info["pools"]] == expected, "eligible groups")
    require(bool(expected) == bool(info["probes"]), "unneeded fallback checks")
    if expected:
        target.update(k for k in info["probes"].values() if values[k][0] == full)
        choose = schedule(info, lengths)

    def check(suggestion, keys, policy):
        correct = choose(keys, policy)
        if not suggestion:
            require(correct is None and suggestion is None, "missing fit")
            return None
        require(correct == suggestion[:3] and len(suggestion) == 4, "conditional priority")
        answer = suggestion[3]
        require(values[answer] == [full, 0, False], "failed nomination")
        target.add(answer)
        return answer

    groups = []
    raw_count = 0
    for j, p in enumerate(info["pools"]):
        require(set(p["actions"]) == set(SWITCHES), "missing policy")
        actions = {m: check(p["actions"][m], p["members"], m) for m in SWITCHES}
        if j == 0:
            require(set(p["searches"]) == set(SEARCHES), "source search")
            for method, s in p["searches"].items():
                trials = s["trials"]
                raw_count += 1 + len(trials)
                require(
                    len(trials) == len(set(trials)) <= 8
                    and set(trials).isdisjoint([start, *failures]),
                    "source budget",
                )
                winner = s["selected"]
                require(
                    winner in [start, *failures, *trials] and values[winner] == s["repeat"],
                    "search witness",
                )
                ok = values[winner][0] == full
                require(
                    s["status"] == ("proposed" if ok else "miss")
                    and ok == any(values[k][0] == full for k in trials),
                    "search verdict",
                )
                actions[method] = winner if ok else None
                if ok:
                    target.add(winner)
            if not actions["adaptive"]:
                extra = p["augmented"][len(failures) :]
                require(
                    p["augmented"][: len(failures)] == failures
                    and set(extra) <= set(p["searches"]["adaptive"]["trials"]),
                    "unavailable provider",
                )
                actions["again"] = check(p["again"], p["augmented"], "single")
            actions["combined"] = actions["adaptive"] or actions.get("again")
        groups.append(actions)
    require(
        target == set(data["nominees"]) and len(target) == len(data["nominees"]),
        "full grade roster",
    )
    require(
        len(data["times"])
        == len(data["calls"])
        >= len(set(owners) | {start}) + len(info["probes"]) + raw_count,
        "public charges",
    )
    accounting(data["time"], data["times"])
    return admitted, groups


def verify(public, table, grade=None):
    if grade is not None:
        require(isinstance(grade, dict) and grade, "missing grade")
    require(
        table["public"] == sha(public) and table["rows"].keys() == public["rows"].keys(),
        "wrong sizes",
    )
    require(
        len(public["rows"]) == 120 and sum(public["counts"].values()) == 378, "static exclusions"
    )
    if grade:
        require(
            grade["public"] == sha(public)
            and grade["pin"] == public["pin"]
            and grade["rows"].keys() == public["rows"].keys(),
            "different grade",
        )
    for r in (public, grade):
        if r:
            accounting(r["total"], [r["setup"], *(q["time"] for q in r["rows"].values())])
    count = Counter()
    stats = defaultdict(Counter)
    wins = defaultdict(set)
    available = defaultdict(set)
    gaps = Counter()
    details = {}
    for key, row in public["rows"].items():
        info = row["info"]
        originals, groups = check_decisions(row, table["rows"][key])
        n = len(info["owners"])
        count.update(
            tasks=1,
            originals=n,
            eligible=bool(groups),
            pairs=max(0, len(groups) - 1),
            original_public=len(originals),
            public_calls=len(row["calls"]),
            different_sources=len(info["values"]),
            nominated=len(row["nominees"]),
            all_failed=not originals,
            base_pass=info["values"][info["initial"]][0] == 2 ** info["width"] - 1,
        )
        passed = set()
        if grade:
            g = grade["rows"][key]
            count.update(reserved=g["reserved"], grade_calls=2 * len(row["nominees"]))
            require(cost(g["reconstruction"]) <= cost(g["time"]), "rebuild charge")
            require(
                12 <= g["reserved"] <= 128 and len(g["runs"]) == 2 * bool(row["nominees"]),
                "grade budget",
            )
            if g["runs"]:
                a, b = g["runs"]
                require(a == b and set(a) == set(row["nominees"]), "missing repeated grade")
                public_mask = 2 ** info["width"] - 1
                full = 2 ** (info["width"] + g["reserved"]) - 1
                require(
                    all(
                        natural(v) and v <= full and (v & public_mask) == public_mask
                        for v in a.values()
                    ),
                    "public mismatch",
                )
                passed = {k for k, v in a.items() if v == full}
            count.update(
                original_pass=len(passed.intersection(originals)),
                solved_by_input=bool(passed.intersection(originals)),
            )
        details[key] = {"originals": n, "public": len(originals), "eligible": bool(groups)}
        if groups:
            p = info["pools"][0]
            missing = (1 << info["width"]) - 1
            for k in p["members"]:
                missing &= ~info["values"][k][0]
            size = missing.bit_count()
            gaps[size] += 1
            details[key]["uncovered"] = size
            for k in info["probes"].values():
                missing &= ~info["values"][k][0]
            count["covered_with_fallbacks"] += not missing
            count["eligible_all_failed"] += not originals
            if grade:
                count["eligible_no_passing_original"] += not passed.intersection(originals)
        for j, actions in enumerate(groups):
            for method, choice in actions.items():
                name = ("pairs/" if j else "pool/") + method
                s = stats[name]
                available[name].add((key, j))
                s["opportunities"] += 1
                s["proposals"] += int(bool(choice))
                if not j and method in SEARCHES:
                    s["trials"] += len(info["pools"][0]["searches"][method]["trials"])
                if grade and choice:
                    if choice in passed:
                        wins[name].add((key, j))
                        s["accepted"] += 1
                        s["also_an_original"] += int(choice in info["owners"])
                        s["no_passing_original"] += int(not passed.intersection(originals))
                        details[key].setdefault("passed", []).append([j, method])
                    else:
                        s["rejected"] += 1
    require(
        count["originals"] == 589 and (not grade or count["reserved"] == 9459), "incomplete roster"
    )
    comparison = {}
    for k, s in stats.items():
        s["no_fit"] = s["opportunities"] - s["proposals"]
        if grade:
            s["tasks_solved"] = len({i for i, j in wins[k]})
            s["missed"] = s["opportunities"] - s["accepted"]
            # The second pass is attempted only after an adaptive miss.
            first = wins[k.split("/")[0] + "/single"] & available[k]
            comparison[k] = [len(first - wins[k]), len(wins[k] - first), len(first & wins[k])]
    return {
        "counts": count,
        "uncovered_inputs_per_pool": gaps,
        "methods": dict(stats),
        "single_only_other_only_both": comparison,
        "public": public["total"],
        "grade": grade["total"] if grade else None,
        "details": details,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--public", type=Path, default=PUBLIC)
    p.add_argument("--grade", type=Path, default=GRADE)
    p.add_argument("--sizes", type=Path, default=SIZES)
    p.add_argument("--rebuild", type=Path)
    p.add_argument("--before-grade", action="store_true")
    p.add_argument("--details", action="store_true")
    opts = p.parse_args()
    public = load(opts.public)
    if opts.rebuild:
        sizes(opts.rebuild, opts.sizes.parent, public)
    table = load(opts.sizes)
    if opts.public == PUBLIC:
        require(
            sha(public) == "165e0150767c2cdbe407629013f7cb55b3ed5cdc8e0cfe8ca1af6a7008484abb",
            "public digest",
        )
    if opts.sizes == SIZES:
        require(
            sha(table) == "7419b8d182a5f32ea5766f9d7ec0a61205a5657bfbc642036265e884733f80db",
            "size digest",
        )
    grade = None if opts.before_grade else load(opts.grade)
    if grade is not None and opts.grade == GRADE:
        require(
            sha(grade) == "a132426bbeaabe1967c5d881e6f54baf7c16548f77e4c2978218a12c6632cbc7",
            "grade digest",
        )
    r = verify(public, table, grade)
    if not opts.details:
        r.pop("details")
    print(json.dumps(r, indent=2, sort_keys=True))
