"""Nominate bounded output combinations and rerun the generated code in WASI."""

from __future__ import annotations

import argparse
import itertools
from pathlib import Path

from mosaic.edits import bits
from mosaic.lattice import Conflict, Formula, fit_signs

from .collective import DATA_ID, read, write
from .collective_data import inventory
from .collective_runtime import build, clock, spent
from .evidence import ROOT, require, sha
from .evidence import read as checkpoint
from .lattice_inputs import FILES, GUEST, bodies
from .study import atomic

INPUTS = ROOT / "results" / "lattice-inputs.json.gz"
SEARCH = ROOT / "results" / "lattice-search.json.gz"
GRADE = ROOT / "results" / "lattice-grade.json.gz"


def derive(row, obs):
    """Decide from public comparisons only. All indices refer to the archived table."""
    for group in row["pools"]:
        if any(row["values"][i][0] == (1 << row["width"]) - 1 for i in [row["base"], *group]):
            yield "passing"
            continue
        if len(set(group) - {row["base"]}) < 2:
            yield "insufficient"
            continue
        use = [i for i in group if i != row["base"] and obs["columns"][str(i)] is not None]
        if len(use) < 2:
            yield "unsupported"
            continue
        columns = [obs["columns"][str(i)] for i in use]
        widths = obs["shape"][1]
        fit = fit_signs(columns, widths)
        if isinstance(fit, Conflict):
            yield [fit.at_least, fit.at_most]
            continue

        def encode(formula, use=use):
            return [
                formula.lower,
                [[use[b.bit_length() - 1] for b in bits(t)] for t in formula.terms],
            ]

        pair = None
        full = (1 << sum(widths)) - 1
        for i, j in itertools.combinations(range(len(use)), 2):
            a, b = columns[i]
            c, d = columns[j]
            if (a & c) == full and not (b & d):
                pair = encode(Formula(True, ((1 << i) | (1 << j),)))
                break
            if a | c == full and not (b | d):
                pair = encode(Formula(False, ((1 << i) | (1 << j),)))
                break
        yield {
            "lower": encode(fit.lower),
            "upper": encode(fit.upper),
            "primary": "lower" if fit.simplest_bound.lower else "upper",
            "pair": pair,
        }


def render(case, row, shape, sources, recipe):
    """Use only normalized original bodies and a closed min/max template."""
    name = case["fn"]
    args = case["args"]
    reserved = {"list", "isinstance", "zip", "tuple", "min", "max"}
    require(not reserved.intersection([name, *args]), "shadowed builtin")
    require(not any(s.startswith("__") for s in args), "helper collision")
    lower, terms = recipe
    called = sorted({i for term in terms for i in term})
    require(len(called) >= 2, "single worker cannot be a new fit")
    header = f"def {name}("
    functions = []
    body = []
    params = ", ".join(f"({a}[:] if isinstance({a},list) else {a})" for a in args)
    vector = shape in ("list", "tuple")
    variables = {}
    for k, i in enumerate(called):
        src = sources[row["keys"][i]]
        require(src.startswith(header), "unexpected source")
        functions.append(f"def __provider{k}(" + src[len(header) :])
        body.append(f"    __v{k} = __provider{k}({params})")
        variables[i] = f"__row[{k}]" if vector else f"__v{k}"

    def call(op, values):
        return values[0] if len(values) == 1 else op + "(" + ", ".join(values) + ")"

    outer, inner = ("max", "min") if lower else ("min", "max")
    expression = call(outer, [call(inner, [variables[i] for i in term]) for term in terms])
    if vector:
        cols = ", ".join(f"__v{k}" for k in range(len(called)))
        expression = f"{shape}({expression} for __row in zip({cols}, strict=True))"
    return "\n".join(
        [*functions, header + ", ".join(args) + "):", *body, "    return " + expression, ""]
    )


def plans(case, row, obs):
    sources = bodies(case)
    trials = {}

    def add(recipe):
        if recipe is None:
            return None
        text = render(case, row, obs["shape"][0], sources, recipe)
        key = sha(text.encode())
        require(trials.setdefault(key, text) == text, "program hash")
        return [key, recipe]

    decisions = []
    for plan in derive(row, obs):
        if isinstance(plan, dict):
            plan = {k: v if k == "primary" else add(v) for k, v in plan.items()}
        decisions.append(plan)
    return decisions, trials


def search(case, row, obs, engine):
    start = clock()
    decisions, trials = plans(case, row, obs)
    cost = spent(start)
    measured = {}
    if trials:
        with engine.session() as (setup, execute):
            setup(case)
            for key, src in trials.items():
                measured[key] = execute(src)
                require(
                    measured[key] == [(1 << row["width"]) - 1, 0, False], "bound failed in public"
                )
    return {"plans": decisions, "measured": measured, "planning": cost, "time": spent(start)}


def grade(case, row, obs, engine, prior):
    start = clock()
    decisions, trials = plans(case, row, obs)
    require(
        decisions == prior["plans"] and trials.keys() == prior["measured"].keys(),
        "changed nominations",
    )
    answers = []
    labels = {}
    if trials:
        checks = {**case, "tests": case["public"] + case["gate"]}
        for _ in range(2):
            with engine.session("collective_judge.py") as (setup, execute):
                setup(checks, "tests")
                answers.append({k: execute(src) for k, src in trials.items()})
        require(answers[0] == answers[1], "unstable grade")
        sources = bodies(case)
        involved = {
            i
            for pool, plan in zip(row["pools"], decisions, strict=True)
            if isinstance(plan, dict)
            for i in pool
            if i != row["base"] and obs["columns"][str(i)] is not None
        }
        with engine.session("lattice_agreement.py") as (setup, execute):
            setup(checks, "tests")
            for i in sorted(involved):
                labels[str(i)] = execute(sources[row["keys"][i]])
            for key, src in trials.items():
                labels[key] = execute(src)
                require(
                    sum((v == 0) << i for i, v in enumerate(labels[key])) == answers[0][key],
                    "independent label drift",
                )
    return {"hidden": len(case["gate"]), "answers": answers, "labels": labels, "time": spent(start)}


def run(dest, inputs, public=None):
    start = clock()
    raw = read(inputs)
    require(
        raw["probe"] == sha(GUEST.read_bytes())
        and raw["public"] == [sha(f.read_bytes()) for f in FILES],
        "previous observations",
    )
    cases, _, blob = inventory()
    require(sha(cases) == raw["archive"] == DATA_ID, "archive drift")
    roster = {r["n"]: r for r in cases}
    history = read(public) if public else None
    dest.mkdir(parents=True, exist_ok=True)
    label = GRADE.name if public else SEARCH.name
    pin = {
        "inputs": sha(raw),
        "public": sha(history) if history else None,
        "compiler": sha(
            [
                sha(f.read_bytes())
                for f in [
                    Path(__file__),
                    ROOT.parent / "mosaic/lattice.py",
                    ROOT / "lattice_agreement.py",
                    ROOT / "collective_judge.py",
                    ROOT / "collective_guest.py",
                ]
            ]
        ),
    }
    if history:
        require(history["pin"] == {**pin, "public": None}, "public stamp")
    rows = {}
    result = {"pin": pin, "rows": rows}
    with build(blob) as engine:
        require(engine.version == raw["runtime"], "different WASI version")
        result["setup"] = spent(start)
        for path in FILES:
            for row in read(path)["cases"]:
                n = row["id"]
                key = str(n)
                obs = raw["rows"][key]
                p = dest / f"{label.split('.')[0]}-{key}.json"
                if not p.exists():
                    args = roster[n], row, obs, engine
                    data = grade(*args, history["rows"][key]) if public else search(*args)
                    atomic(p, [sha([pin, n, data]), data])
                stamp, data = checkpoint(p)
                require(sha([pin, n, data]) == stamp, "stale result")
                rows[key] = data
                print(label, n, len(rows), len(data.get("measured", {})), flush=True)
    require(len(rows) == 68, "missing task")
    result["time"] = spent(start)
    out = dest / label
    if not out.exists():
        write(out, result)
    require(read(out)["rows"] == rows, "changed result")
    print(sha(read(out)), read(out)["time"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--inputs", type=Path, default=INPUTS)
    p.add_argument("--public", type=Path)
    a = p.parse_args()
    run(a.folder, a.inputs, a.public)
