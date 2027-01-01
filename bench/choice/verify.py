"""Offline recount of worker decisions, measured programs, all controls and charges."""

from __future__ import annotations

import argparse
import math
import random
import re
from collections import Counter, defaultdict
from functools import reduce
from operator import or_
from pathlib import Path

from ..evidence import require, sha
from ..verify_fresh import RESULTS, read_gz
from ..verify_records import ALL, SITES, charge

MODEL = "7f4030143c1c477224c5434f8272c662a8b042079a0a584f0a27a1684fe2e1fa"
GENERATED = RESULTS / "choices.json.gz"
PUBLIC = RESULTS / "choice-search.json.gz"
GRADE = RESULTS / "choice-grade.json.gz"
SEALS = {
    PUBLIC: "0322b31fc7120605e4a5f107578d8378d592566111f681078e6d516b58cc0642",
    GRADE: "77db4ae584a7e72b83f10043847e055cd7b71c51c67840d53acb5cdd4f742369",
    GENERATED: "213c880efc5fb07ebb84b5590c10c9b7e1151e546b062c478591b2758e164f98",
}
METHODS = ("select", "record", "pass", "tips", "adaptive", "distance", "greedy", "whole", "evolve")
POOLS = ("model", "first", "sweep")
ROSTER = {f"{name}-{seed}" for name in SITES for seed in range(416101, 416105)}


def hashed(key):
    return type(key) is str and re.fullmatch("[0-9a-f]{64}", key)


def generation(data):
    totals = Counter()
    usage = Counter()
    labels = Counter()
    pin = data["identity"]
    require(
        pin["weights"] == MODEL and hashed(pin["library"]) and hashed(pin["driver"]),
        "generation identity",
    )
    require(
        set(data["tasks"]) == ROSTER
        and {m: r["sites"] for m, r in data["modules"].items()} == SITES,
        "task population",
    )
    totals.update(charge(data["startup"]))
    for m in data["modules"].values():
        totals.update(charge(m["cost"]))
    for task in data["tasks"].values():
        totals.update(charge(task["init"]))
        require(len(task["rounds"]) == 3, "rounds")
        for turn in task["rounds"]:
            totals.update(charge(turn["cost"]))
            answers = []
            for batch in turn["batches"]:
                measured = charge({key: batch[key] for key in ("wall", "cpu")})
                require(
                    0 < batch["tokens"] <= 768
                    and batch["tokens"] == sum(r["n"] for r in batch["responses"]),
                    "token count",
                )
                usage.update(measured)
                usage.update(batches=1, tokens=batch["tokens"], calls=len(batch["responses"]))
                answers.extend(batch["responses"])
            require(len(answers) == len(turn["changes"]) == 4, "workers")
            require(
                all(
                    type(c["index"]) is int and 0 <= c["index"] < len(c["menu"])
                    for c in turn["changes"]
                ),
                "off-menu edit",
            )
            for response, edit in zip(answers, turn["changes"], strict=True):
                require(
                    hashed(response["tokens"])
                    and hashed(response["prompt"])
                    and type(response["n"]) is int
                    and response["n"] > 0,
                    "input hash",
                )
                scores = response["logits"]
                require(
                    len(scores) == 4
                    and all(type(x) in (float, int) and math.isfinite(x) for x in scores),
                    "logit",
                )
                require(response["choice"] == "ABCD"[scores.index(max(scores))], "raw label")
                size = len(edit["menu"])
                require(
                    2 <= size <= 4 and edit["index"] == scores.index(max(scores[:size])),
                    "constrained action",
                )
                labels["ABCD"[edit["index"]]] += 1
    require(
        totals["wall"] >= usage["wall"] and totals["cpu"] >= usage["cpu"], "unaccounted generation"
    )
    return totals, usage, labels


def histories(data, trial, task, pool):
    name, raw = task.split("-")
    programs = trial["programs"]
    histories = []
    charges = 0
    for i in range(4):
        rng = random.Random(f"q3-record:{int(raw)}:{i}:{name}")
        panel = sum(1 << j for j in rng.sample(range(48), 12))
        used = set()
        kept = 0
        history = []
        for turn in data["rounds"]:
            order = rng.sample(range(SITES[name]), SITES[name])
            menu = [v for v in order if v not in used][:4]
            change = turn["changes"][i]
            j = change["index"] if pool == "model" else 0
            attempted = [kept ^ (1 << x) for x in menu]
            before = programs[str(kept)][1] & panel
            if pool == "sweep":
                j = max(
                    range(len(menu)),
                    key=lambda t, tries=attempted, current=panel: (
                        programs[str(tries[t])][1] & current
                    ).bit_count(),
                )
                history.extend(attempted)
            else:
                history.append(attempted[j])
            used.add(menu[j])
            candidate = attempted[j]
            code, points = programs[str(candidate)]
            after = points & panel
            if after.bit_count() > before.bit_count():
                kept = candidate
            if pool == "model":
                require(
                    change
                    == {
                        "menu": menu,
                        "index": j,
                        "site": menu[j],
                        "before": before,
                        "after": after,
                        "proposal": code,
                        "current": programs[str(kept)][0],
                    },
                    "worker replay",
                )
        charges += 1 + len(history)
        histories.append([*history, kept])
    require(trial["pools"][pool]["runs"] == histories, "discarded versions")
    return histories, charges


def decisions(group, name, programs, histories):
    expected = list(
        dict.fromkeys(
            [
                0,
                *(
                    [r[-1] for r in histories]
                    if name == "tips"
                    else [m for r in histories for m in r]
                ),
            ]
        )
    )
    arm = group["arms"][name]
    chain = arm["chain"]
    size = len(expected)
    limit = 0 if name == "select" else 8
    require(
        chain[:size] == expected
        and len(set(chain)) == len(chain) <= size + limit
        and len(arm["steps"]) == len(chain) - size,
        "history order or budget",
    )
    space = reduce(or_, expected)
    require(
        all(type(m) is int and 0 <= m and not m & ~space and str(m) in programs for m in chain),
        "unavailable edit",
    )
    passed = [j for j, m in enumerate(chain) if programs[str(m)][1] == ALL]
    if passed:
        i = passed[0]
        require(
            arm["choice"] == chain[i]
            and len(chain) == max(size, i + 1)
            and arm["status"] == ("selected" if i < size else "recovered"),
            "wrong nomination",
        )
    else:
        require(
            arm["choice"] in chain and arm["status"] in ("budget", "exhausted", "no_proposal"),
            "bogus witness",
        )
    return chain


def checks(row, observed, choices):
    require(row["tests"].keys() == observed.keys() and hashed(row["original"]), "grade population")
    result = set()
    for key, entry in row["tests"].items():
        charge(entry["cost"])
        answers = entry["answers"]
        require(
            len(answers) == 1 + int(int(key) in choices) and answers[0] == answers[-1], "repeats"
        )
        score, ok = answers[0]
        require(
            type(score) is int
            and type(ok) is bool
            and score == observed[key][1]
            and (not ok or score == ALL),
            "public verification",
        )
        if ok:
            result.add(int(key))
        if observed[key][0] == row["original"]:
            require(ok, "original rejected")
    return result


def recount(inputs, search, grade=None):
    generator, inference, letters = generation(inputs)
    scores = defaultdict(Counter)
    costs = defaultdict(Counter)
    verified = defaultdict(set)
    unique = set()
    solved_bases = defaultdict(set)
    for data in (search, grade):
        if data is not None:
            require(
                set(data["rows"]) == ROSTER and data["modules"].keys() == SITES.keys(), "roster"
            )
            charge(data["cost"])
            require(data["pin"]["choices"] == sha(inputs), "collection seal")
    require(search["pin"]["search"] is None and hashed(search["pin"]["source"]), "search version")
    if grade:
        require(grade["pin"] == {**search["pin"], "search": sha(search)}, "grade seal")
    common = Counter()
    for data in (search, grade):
        if data:
            for t in data["modules"].values():
                common.update(charge(t))
    for key in sorted(ROSTER):
        task = inputs["tasks"][key]
        row = search["rows"][key]
        programs = row["programs"]
        common.update(charge(row["setup"]))
        require(
            row["base"] == programs["0"][0]
            and programs["0"][1] != ALL
            and set(row["pools"]) == set(POOLS),
            "task identity",
        )
        require(
            all(hashed(h) and type(v) is int and 0 <= v <= ALL for h, v in programs.values())
            and len({h for h, v in programs.values()}) == len(programs),
            "public measurements",
        )
        chosen = {a["choice"] for p in row["pools"].values() for a in p["arms"].values()}
        gate = grade["rows"][key] if grade else None
        if gate:
            passed = checks(gate, programs, chosen)
            common.update(charge(gate["setup"]))
        else:
            passed = {int(m) for m, (_, v) in programs.items() if v == ALL}
        visited = set()
        for tag in POOLS:
            group = row["pools"][tag]
            runs, worker_checks = histories(task, row, key, tag)
            histories_all = {m for run in runs for m in run}
            already = any(programs[str(m)][1] == ALL for m in histories_all)
            allowed = METHODS if tag == "model" else ["record"]
            require(set(group["arms"]) == set(allowed), "methods")
            for name in allowed:
                method = name if tag == "model" else tag
                arm = group["arms"][name]
                choice = arm["choice"]
                path = decisions(group, name, programs, runs)
                visited.update(map(str, path))
                solved = arm["status"] in ("recovered", "selected") and choice in passed
                gain = solved and not already
                if solved:
                    verified[method].add(key)
                if gain:
                    solved_bases[method].add(row["base"])
                stats = scores[method]
                stats.update(
                    solved=int(solved),
                    originals=int(already),
                    eligible=int(not already),
                    recovered=int(gain),
                    misses=int(not solved and not already),
                    loss=int(not solved and already),
                    multi=int(gain and all(choice & ~reduce(or_, run) for run in runs)),
                    rejected=int(not solved and arm["status"] in ("selected", "recovered")),
                    trials=len(arm["steps"]),
                    exact=int(bool(gain and gate and programs[str(choice)][0] == gate["original"])),
                )
                cost = costs[method]
                cost.update(local_checks=worker_checks, search_programs=len(path))
                cost.update(charge(group["generation"]))
                cost.update(charge(arm["cost"]))
                if gate:
                    for m in path:
                        cost.update(charge(gate["tests"][str(m)]["cost"]))
        require(visited == set(programs), "unaccounted execution")
        unique.add(row["base"])
    for method, cost in costs.items():
        cost.update(common)
        if method in METHODS:
            cost.update(generator)
        scores[method].update(
            distinct=len(solved_bases[method]),
            only_record=len(verified["record"] - verified[method]),
            only_other=len(verified[method] - verified["record"]),
        )
    return {
        "inference": inference,
        "generation": generator,
        "choices": letters,
        "distinct": len(unique),
        "scores": dict(scores),
        "costs": dict(costs),
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--inputs", type=Path, default=GENERATED)
    p.add_argument("--search", type=Path, default=PUBLIC)
    p.add_argument("--grade", type=Path, default=GRADE)
    p.add_argument("--public-only", action="store_true")
    args = p.parse_args()

    def load(path):
        data = read_gz(path)
        if path in SEALS:
            require(sha(data) == SEALS[path], "published artifact")
        return data

    report = recount(
        load(args.inputs), load(args.search), None if args.public_only else load(args.grade)
    )
    print("Public choices" if args.public_only else "After verification")
    for k in ("inference", "generation", "choices", "distinct"):
        print(k, report[k])
    for method, stats in report["scores"].items():
        print(method, dict(stats), dict(report["costs"][method]))


if __name__ == "__main__":
    main()
