"""Generate model-free controls, seal all searches and independently replay every choice."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from mosaic.engine import solve
from mosaic.unittest_probe import comparison

from ..controlled import elapsed, timer
from ..distance_study import observed
from ..evidence import ROOT, read, require, sha
from ..experience import NAMES, PATH, TARGET
from ..kernels import evaluate, flip, function
from ..learned_order_study import space_for
from ..record_inputs import MODULES, Library
from ..study import atomic
from ..verify_experience import score
from ..verify_fresh import read_gz, write
from .generate import PIN, SEEDS, STEPS, apply, decide, remaining, start_states

METHODS = ("select", "record", "pass", "tips", "adaptive", "distance", "greedy", "whole", "evolve")
GENERATORS = ("model", "first", "sweep")
SEARCH = "choice-search.json.gz"
GRADE = "choice-grade.json.gz"
ROSTER = [(f"{n}-{s}", n, s) for n in MODULES for s in SEEDS]


def identity():
    files = sorted((ROOT.parent / "mosaic").glob("*.py"))
    files += [
        ROOT / p
        for p in (
            "choice/generate.py",
            "choice/study.py",
            "choice/local.py",
            "record_inputs.py",
            "kernels.py",
            "distance_study.py",
            "learned_order_study.py",
            "verify_experience.py",
        )
    ]
    return sha([sys.version, *[sha(p.read_bytes()) for p in files]])


def workers(k, seed, task, generator):
    start = timer()
    agents = start_states(k, seed)
    require(len(task["rounds"]) == STEPS, "step count")
    for step, data in enumerate(task["rounds"]):
        if generator == "model":
            # These are the only bytes from the inference stage affecting actions.
            # Recompute each prompt hash and all local tests before using the history.
            outputs = [item for b in data["batches"] for item in b["responses"]]
            require(decide(k, agents, step, outputs) == data["changes"], "changed worker decision")
        else:
            for a in agents:
                menu = remaining(a, step)
                if generator == "first":
                    apply(k, a, menu[0])
                    continue
                require(generator == "sweep", "unknown generator")
                scores = []
                for site in menu:
                    proposal = flip(a["text"], k.sites[site])
                    a["history"].append(proposal)
                    scores.append(k.measure(proposal, indices=a["indices"]))
                picked = max(range(len(menu)), key=lambda i: scores[i].bit_count())
                a["used"].append(menu[picked])
                if scores[picked].bit_count() > a["best"].bit_count():
                    a["best"] = scores[picked]
                    a["text"] = a["history"][picked - len(menu)]
    return [a["history"] + [a["text"]] for a in agents], elapsed(start)


def coordinates(k, base):
    """Convert whole lines into a model-independent, common set of coordinates."""
    old = base.splitlines(True)
    changed = {
        line: (1 << i, flip(base, site).splitlines(True)[line])
        for i, site in enumerate(k.sites)
        for line in [site[0]]
    }
    require(len(changed) == len(k.sites), "duplicate site")

    def mask_of(text):
        mask = 0
        for j, (a, b) in enumerate(zip(old, text.splitlines(True), strict=True)):
            if a != b:
                require(j in changed and b == changed[j][1], "unauthorized line")
                mask |= changed[j][0]
        return mask

    def render(mask):
        require(type(mask) is int and 0 <= mask < 1 << len(changed), "mask")
        result = old.copy()
        for j, (bit, line) in changed.items():
            if mask & bit:
                result[j] = line
        return "".join(result)

    return mask_of, render


def search(k, base, runs, mask_of, programs, method, seed):
    start = timer()
    texts = list(
        dict.fromkeys([r[-1] for r in runs] if method == "tips" else [t for r in runs for t in r])
    )
    space = space_for(base, texts)
    aggregate = method in ("record", "pass", "tips")
    expected = [v for _, v in k.public]
    chain = []

    def measure(tree, role):
        text = tree[PATH]
        mask = mask_of(text)
        if method == "distance":
            rec = observed(k, text)
            result = rec["passed"]
        elif not aggregate:
            result = k.measure(text)
            rec = {"passed": result}
        else:
            fn = function(text, k.fn, k.env)
            actual = [evaluate(fn, args) for args, _ in k.public]
            result = sum(
                1 << i for i, (a, b) in enumerate(zip(actual, expected, strict=True)) if a == b
            )
            rec = {"passed": int(result == TARGET)}
            if method != "pass" and not rec["passed"] and (hint := comparison(actual, expected)):
                rec["comparison"] = ["record", *hint]
        require(
            programs.setdefault(str(mask), [sha(text), result]) == [sha(text), result],
            "verdict drift",
        )
        chain.append(mask)
        return rec

    plan = solve(
        space,
        ["record"] if aggregate else NAMES,
        measure,
        budget=0 if method == "select" else 8,
        method="separate"
        if aggregate
        else "adaptive"
        if method in ("select", "distance")
        else method,
        interactions=aggregate,
        compact=aggregate,
        distance=method == "distance",
        seed=seed,
    )
    choice = plan["winner"]
    if choice is None:
        choice = plan["residual"]["witness"]
    return {
        "chain": chain,
        "status": plan["status"],
        "choice": mask_of(space.render(choice)[PATH]),
        "steps": [r["decision"]["arm"] for r in plan["trace"] if r["role"] == "search"],
        "cost": elapsed(start),
    }


def trial(k, seed, task):
    start = timer()
    base = k.broken(seed)
    mask_of, _ = coordinates(k, base)
    result = {"base": sha(base), "pools": {}, "programs": {}, "setup": elapsed(start)}
    for label in GENERATORS:
        runs, price = workers(k, seed, task, label)
        group = {"generation": price, "runs": [[mask_of(t) for t in r] for r in runs], "arms": {}}
        result["pools"][label] = group
        shift = seed % len(METHODS)
        for method in METHODS[shift:] + METHODS[:shift] if label == "model" else ["record"]:
            group["arms"][method] = search(k, base, runs, mask_of, result["programs"], method, seed)
    return result


def grade(k, seed, task, record):
    start = timer()
    base = k.broken(seed)
    require(record["base"] == sha(base) and score(k.text, k) == (TARGET, True), "calibration")
    mask_of, render = coordinates(k, base)
    chosen = set()
    for label, group in record["pools"].items():
        runs, _ = workers(k, seed, task, label)
        require(
            [[mask_of(text) for text in run] for run in runs] == group["runs"], "different programs"
        )
        chosen.update(v["choice"] for v in group["arms"].values())
    result = {"original": sha(k.text), "setup": elapsed(start), "tests": {}}
    for key, (fingerprint, bits) in record["programs"].items():
        start = timer()
        text = render(int(key))
        require(sha(text) == fingerprint, "program digest")
        probes = [list(score(text, k)) for _ in range(1 + int(int(key) in chosen))]
        require(probes[0][0] == bits and probes[0] == probes[-1], "changed judgment")
        result["tests"][key] = {"answers": probes, "cost": elapsed(start)}
    return result


def run(folder, inputs, public=None):
    start = timer()
    folder.mkdir(exist_ok=True, parents=True)
    raw = read_gz(inputs)
    require(
        raw["identity"]["weights"] == PIN and set(raw["tasks"]) == {key for key, _, _ in ROSTER},
        "wrong roster",
    )
    pin = identity()
    prior = read_gz(public) if public else None
    stage = GRADE if public else SEARCH
    stamp = {"choices": sha(raw), "source": pin, "search": sha(prior) if prior else None}
    if prior:
        require(prior["pin"] == {**stamp, "search": None}, "unrelated search")
    record = {"pin": stamp, "rows": {}, "modules": {}}
    kernels = {}
    for key, name, seed in ROSTER:
        path = folder / (stage.split(".")[0] + "-" + key + ".json")
        if name not in kernels:
            before = timer()
            kernels[name] = Library(name, grade=bool(public))
            record["modules"][name] = elapsed(before)
        task = raw["tasks"][key]
        if not path.exists():
            row = (
                grade(kernels[name], seed, task, prior["rows"][key])
                if prior
                else trial(kernels[name], seed, task)
            )
            atomic(path, [sha([stamp, key, row]), row])
        code, row = read(path)
        require(sha([stamp, key, row]) == code, "stale row")
        record["rows"][key] = row
        print(key, len(record["rows"]), flush=True)
    require(pin == identity(), "code drift")
    record["cost"] = elapsed(start)
    dst = folder / stage
    if not dst.exists():
        write(dst, record)
    saved = read_gz(dst)
    require(saved["pin"] == stamp and saved["rows"] == record["rows"], "different output")
    print(stage, sha(saved), saved["cost"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("inputs", type=Path)
    p.add_argument("folder", type=Path)
    p.add_argument("--public", type=Path)
    args = p.parse_args()
    run(args.folder, args.inputs, args.public)
