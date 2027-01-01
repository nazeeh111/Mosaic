"""What if there is exactly one failed implementation in the public archive?"""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

from mosaic.call_facts import catalog, facts
from mosaic.edits import Space
from mosaic.engine import solve
from mosaic.offsets import proposals
from mosaic.switches import decide

from .collective import PATH, base, local_edits, unit
from .collective_data import LOCK
from .collective_data import ROOT as CACHE
from .collective_runtime import build, clock, spent
from .evidence import read, require, sha
from .mbpp_inputs import inventory
from .mbpp_study import PANEL, RUNTIME
from .offset_study import INPUT
from .study import atomic
from .switch_study import controls, render
from .verify_collective import accounting, load, natural
from .verify_mbpp import PUBLIC

METHODS = ("ordinary", "compose", "order", "local", "fallback")


def singleton(info):
    failures = [
        k
        for k in info["owners"]
        if k != info["initial"] and info["values"][k][0] != 2 ** info["width"] - 1
    ]
    return failures[0] if len(failures) == 1 else None


def plan(case, info, ask):
    start = base(case)
    key = singleton(info)
    (text,) = [s for s in case["variants"] if sha(unit(s)) == key]
    original = unit(text)
    known = {k: info["values"][k] for k in (info["initial"], key)}
    width = info["width"]
    target = 2**width - 1
    choices = {}
    values = {}
    programs = {}
    require(
        sha(start) == info["initial"] and all(v[0] != target for v in known.values()), "not failed"
    )

    def query(tree):
        q = sha(tree)
        result = ask(tree[PATH])
        require(
            values.setdefault(q, result) == result and known.get(q, result) == result,
            "unstable public outcome",
        )
        programs[q] = tree[PATH]
        calls.append(q)
        return result[0]

    def test(tree, role):
        v = known[sha(tree)][0] if role in ("base", "input") else query(tree)
        return {"passed": v}

    def linear(trees):
        seen = set(known)
        for tree in trees:
            q = sha(tree)
            if q in seen:
                continue
            seen.add(q)
            if query(tree) == target:
                return q
            if len(calls) == 16:
                break

    def fallback():
        simple = controls(case)
        bodies = {0: text, **simple}
        columns = catalog([facts(x) for x in case["public"]])
        scores = {0: known[key][0]}
        quality = {}
        for i, t in bodies.items():
            q = sha(unit(t))
            if i:
                scores[i] = query(unit(t))
            result = known[q] if i == 0 else values[q]
            quality[i] = (width - scores[i].bit_count(), result[1].bit_count(), len(t.encode()), q)
        for i, t in simple.items():
            if scores[i] == target:
                return sha(unit(t))
        rule = decide(columns, width, {0: scores[0]}, quality, other={i: scores[i] for i in simple})
        if rule:
            tree = unit(render(case, columns, bodies, rule))
            require(query(tree) == target, "incorrect fallback")
            return sha(tree)

    for method in METHODS:
        calls = []
        if method in ("ordinary", "compose"):
            enabled = method == "compose"
            space = Space(start, [original], compose=enabled, composition_version=5)
            r = solve(
                space,
                list(map(str, range(width))),
                test,
                budget=16,
                seed=0,
                reduce=True,
                interactions=not enabled,
                compact=not enabled,
            )
            pick = sha(space.render(r["winner"])) if r["winner"] is not None else None
        elif method == "local":
            pick = linear(unit(s) for s in local_edits(text))
        elif method == "order":
            pick = linear(
                tree for _, tree in proposals(start, original, lexical=True, changed_only=True)
            )
        else:
            pick = fallback()
        require(
            len(calls) <= 16 and (not pick or pick in calls and values[pick] == [target, 0, False]),
            "invalid nomination",
        )
        choices[method] = {"calls": calls, "pick": pick}
    nominees = sorted({row["pick"] for row in choices.values()} - {None})
    return {"input": key, "choices": choices, "values": values, "nominees": nominees}, programs


def transactions(inputs, folder):
    cases, _ = inventory(folder)
    require(sha(cases) == PANEL, "different inputs")
    for case in cases:
        k = str(case["n"])
        info = inputs["rows"][k]["info"]
        if singleton(info):
            yield k, case, info


def verify(data, grade=None):
    prior = load(PUBLIC)
    require(sha(prior) == data["source"] == INPUT, "prior source")
    rows = prior["rows"]
    keys = {k for k, row in rows.items() if singleton(row["info"])}
    require(len(keys) == 17 and data["rows"].keys() == keys, "cohort")
    if grade is not None:
        require(grade["public"] == sha(data) and grade["rows"].keys() == keys, "grade roster")
    for stage in (data, grade):
        if stage:
            accounting(
                stage["total"], [stage["setup"], *(r["time"] for r in stage["rows"].values())]
            )
    counts = {k: Counter() for k in METHODS}
    total = Counter(tasks=len(keys))
    for k, row in data["rows"].items():
        info = rows[k]["info"]
        p = row["plan"]
        answers = p["values"]
        full = 2 ** info["width"] - 1
        require(
            p["input"] == singleton(info) and set(p["choices"]) == set(METHODS),
            "inputs or policies",
        )
        used = [q for method in METHODS for q in p["choices"][method]["calls"]]
        require(
            set(used) == answers.keys() and len(row["times"]) == len(used), "unaccounted source"
        )
        accounting(row["time"], row["times"])
        for ok, errors, bad in answers.values():
            require(
                natural(ok)
                and natural(errors)
                and type(bad) is bool
                and not ok & errors
                and ok | errors <= full
                and (not bad or ok == errors == 0),
                "public result",
            )
        names = sorted({c["pick"] for c in p["choices"].values()} - {None})
        require(names == p["nominees"], "withdrawn nomination")
        total.update(queries=len(used), distinct=len(answers), nominees=len(names))
        if grade is not None:
            g = grade["rows"][k]
            require(12 <= g["reserve"] <= 128 and len(g["runs"]) == 2 * bool(names), "repeat count")
            passes = set()
            if names:
                a, b = g["runs"]
                target = 2 ** (g["reserve"] + info["width"]) - 1
                require(
                    a == b
                    and sorted(a) == names
                    and all(natural(v) and v & full == full and v <= target for v in a.values()),
                    "missing repeated grade",
                )
                passes = {q for q, v in a.items() if v == target}
            total.update(graded=2 * len(names), reserve=g["reserve"])
        for method, c in p["choices"].items():
            pick = c["pick"]
            calls = c["calls"]
            require(
                len(calls) <= 16
                and (
                    pick in calls and answers[pick][0] == full
                    if pick
                    else all(answers[q][0] != full for q in calls)
                ),
                "search result",
            )
            counts[method].update(proposed=bool(pick), queries=len(calls), no_fit=not pick)
            if grade is not None:
                counts[method].update(
                    accepted=pick in passes,
                    rejected=bool(pick and pick not in passes),
                    missed=pick not in passes,
                    same_as_submission=pick in passes and pick in info["owners"],
                )
    return dict(total), {m: dict(c) for m, c in counts.items()}


def run(folder, dest, prior=None):
    require(not dest.exists(), "use a fresh destination")
    start = clock()
    original = load(PUBLIC)
    require(sha(original) == INPUT, "wrong public data")
    cases = list(transactions(original, folder))
    runtime = (CACHE / "runtime/python-3.14.7-wasi_sdk-24.zip").read_bytes()
    require(sha(runtime) == LOCK["guest"]["sha256"], "guest")
    result = {"source": INPUT, "rows": {}}
    if prior:
        verify(prior)
        result["public"] = sha(prior)
    with build(runtime) as engine:
        require(engine.version == RUNTIME, "runtime version")
        result["setup"] = spent(start)
        for k, case, info in cases:
            t = clock()
            if prior:
                p = prior["rows"][k]["plan"]
                q, sources = plan(case, info, lambda body, p=p: p["values"][sha(unit(body))])
                require(q == p, "public replay")
                runs = []
                if p["nominees"]:
                    for _ in range(2):
                        with engine.session("collective_judge.py") as (setup, ask):
                            setup({**case, "all": case["public"] + case["gate"]}, "all")
                            runs.append({x: ask(sources[x]) for x in p["nominees"]})
                row = {"runs": runs, "reserve": len(case["gate"])}
            else:
                times = []
                with engine.session() as (setup, ask):
                    setup(case)

                    def measured(text, times=times, ask=ask):
                        point = clock()
                        value = ask(text)
                        times.append(spent(point))
                        return value

                    p, _ = plan(case, info, measured)
                row = {"plan": p, "times": times}
            result["rows"][k] = {**row, "time": spent(t)}
            print(k, len(result["rows"]), len(p["nominees"]), flush=True)
    result["total"] = spent(start)
    print(sha(result), verify(prior, result) if prior else verify(result), result["total"])
    atomic(dest, result)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory", type=Path)
    cli.add_argument("destination", type=Path)
    cli.add_argument("--public", type=Path)
    args = cli.parse_args()
    run(args.directory, args.destination, read(args.public) if args.public else None)
