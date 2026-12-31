"""Repeat the all-red comparison with real per-check trace events and early exits."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

from mosaic import trace_map
from mosaic.edits import Space
from mosaic.engine import solve
from mosaic.unittest_probe import Coverage

from .evidence import read, require, sha
from .interaction_study import prepare
from .kernels import MANIFEST, Kernel, evaluate
from .learned_order_inputs import PINS, Transfer
from .relation_study import spent, timer
from .study import atomic
from .verify_fresh import RESULTS, read_gz, write
from .verify_interactions import CHOICES, GRADE, HELD, SEARCH, all_passed
from .verify_separation import timing

OUT = RESULTS / "trace-study.json.gz"
SEAL = "0818e6ceb7c989eb62dafa09aa461c7d4178b11005c71d2bc7d4d05fcedb1850"
ARMS = ("full", "short", "base-only", "blind")
ROOT = Path(__file__).resolve().parent.parent


def run(data, arm):
    functions, groups, base, attempts = data
    names = [f"q{i}" for i in range(len(groups))]
    early = arm != "full"
    traced = arm != "blind"
    # Admit only the same lexical combinations as in the earlier trial.
    raw = Space(base, attempts, expand=False)
    allowed = {name: {text} for name, text in base.items()}
    for path, group in raw.paths.items():
        versions = set()
        part = group
        while True:
            versions.add(raw.render(part)[path])
            if not part:
                break
            part = (part - 1) & group
        allowed[path] = versions
    start = timer()
    events = []
    space = Space(base, attempts, assignments=traced, simplify=traced)

    def check(tree, profile=None):
        bound = []
        for j, f in enumerate(functions):
            name = f"u{j:02d}.py"
            require(tree[name] in allowed[name], "unexpected code")
            env = f.env.copy()
            exec(compile(tree[name], str(ROOT / name), "exec"), env)  # noqa: S102
            bound.append(env[f.fn])
        result = count = 0
        for i, group in enumerate(groups):
            passed = True
            with profile.test(i) if profile else nullcontext():
                for j in group:
                    count += 1
                    answers = [evaluate(bound[j], args) == v for args, v in functions[j].public]
                    if not all(answers):
                        passed = False
                        if early:
                            break
            result |= int(passed) << i
        return result, count

    def measure(tree, role):
        value, count = check(tree)
        events.append([sha(tree), role, value, count])
        return {"passed": value}

    cache = {}

    def profile(tree, value):
        key = sha(tree)
        if key not in cache:
            listener = Coverage(ROOT, tree)
            actual, count = check(tree, listener)
            require(actual == value, "instrumented verdict drift")
            cache[key] = listener.data
            events.append([key, "profile", actual, count, len(listener.data)])
        return cache[key]

    cap = {"base-only": 1}.get(arm, 4)
    with patch.object(trace_map, "MAX_PROFILES", cap):
        result = solve(
            space,
            names,
            measure,
            budget=8 if traced else 12,
            method="separate",
            coverage=profile if traced else None,
            interactions=True,
            compact=True,
            map_tests=traced,
        )
    duration = spent(start)
    return {
        "events": events,
        "winner": events[-1][0] if result["winner"] is not None else None,
        "cost": duration,
        "status": result["status"],
    }


def review(data):
    prior, grade = read_gz(SEARCH), read_gz(GRADE)
    require(sha(prior) == CHOICES and sha(grade) == HELD, "changed prior study")
    require(data.keys() == prior["rows"].keys(), "roster")
    totals = defaultdict(Counter)
    for name, arms in data.items():
        case = prior["rows"][name]
        gate = grade["rows"][name]
        target = (1 << len(case["groups"])) - 1
        n = len(case["functions"])
        require(set(arms) == set(ARMS), "policies")
        measured = {k: r["score"] for k, r in case["programs"].items()}
        for arm in ARMS:
            result = arms[arm]
            totals[arm].update(timing(result["cost"]))
            events = result["events"]
            tests = {}
            profiles = set()
            for i, event in enumerate(events):
                key, role, value, count = event[:4]
                require(
                    len(key) == 64 and 0 <= value <= target and len(case["groups"]) <= count <= n,
                    "measurement",
                )
                require(measured.setdefault(key, value) == value, "inconsistent scores")
                if arm == "full":
                    require(count == n, "not full execution")
                if role == "profile":
                    require(
                        len(event) == 5
                        and key in tests
                        and tests[key] == value
                        and key not in profiles
                        and 0 <= event[-1] <= n,
                        "profile",
                    )
                    profiles.add(key)
                else:
                    expected = "base" if not i else "input" if i < 3 else "search"
                    require(
                        role == expected and len(event) == 4 and key not in tests, "program role"
                    )
                    tests[key] = value
                totals[arm]["components"] += count
            require(
                list(tests)[:3] == case["inputs"] and len(tests) <= (15 if arm == "blind" else 11),
                "budget",
            )
            require(len(profiles) <= {"base-only": 1, "blind": 0}.get(arm, 4), "trace limit")
            require(
                (result["winner"] is not None and result["status"] == "recovered")
                or (result["winner"] is None and result["status"] == "budget"),
                "result status",
            )
            hits = [k for k, v in tests.items() if v == target]
            win = result["winner"]
            require(
                hits == ([win] if win else []) and (not win or events[-1][0] == win), "nomination"
            )
            if win:
                require(win == gate["original"], "unrecognized solution")
                verified = gate["results"][win]["tests"]
                require(
                    len(verified) == 2 and all(all_passed(r, n, 64) for r in verified),
                    "independent checks",
                )
                totals[arm][name.split("-")[0]] += 1
            totals[arm].update(
                tests=len(tests), profiles=len(profiles), runs=len(events), accepted=int(bool(win))
            )
    return dict(totals)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--replay", type=Path)
    args = p.parse_args()
    if not args.replay:
        data = read_gz(OUT)
        require(sha(data) == SEAL, "trace study changed")
        print(review(data))
        return
    folder = args.replay
    folder.mkdir(parents=True, exist_ok=True)
    pool = [Transfer(n) for n in PINS] + [Kernel(n) for n in read(MANIFEST)]
    prior = read_gz(SEARCH)
    result = {}
    for key, row in sorted(prior["rows"].items()):
        path = folder / (key + ".json")
        if not path.exists():
            cohort, seed = key.split("-")
            data = prepare(pool, cohort, int(seed))
            require([sha(data[2]), *map(sha, data[3])] == row["inputs"], "input drift")
            require(
                data[1] == row["groups"] and [f.name for f in data[0]] == row["functions"],
                "map drift",
            )
            atomic(path, {arm: run(data, arm) for arm in ARMS})
        result[key] = read(path)
        print(key, {a: len(r["events"]) for a, r in result[key].items() if r["winner"]}, flush=True)
    print(review(result))
    write(folder / OUT.name, result)


if __name__ == "__main__":
    main()
