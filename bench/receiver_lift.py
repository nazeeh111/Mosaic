"""Attribute receiver rewrites to the base and individual donors before testing them."""

from __future__ import annotations

import argparse
import ast
from collections import Counter

from .evidence import ROOT, read, require, sha
from .fresh_search import run, run_candidate
from .native import checkout
from .receiver_pool import FIXTURE, FOLDER, TASKS, interpreter, load, pin
from .receiver_rules import child_rules, distribute, functions, redirects, spelling
from .relation_study import spent, timer
from .study import atomic, patch


def factory_vote(text, info):
    for node in ast.parse(text).body:
        if not isinstance(node, ast.ClassDef) or node.name != info["owner"]:
            continue
        factory = functions(node).get(info["factory"])
        if not factory or not any(spelling(d) == "classmethod" for d in factory.decorator_list):
            return None
        receivers = Counter(
            ast.unparse(call.func.value)
            for call in ast.walk(node)
            if isinstance(call, ast.Call)
            and isinstance(call.func, ast.Attribute)
            and call.func.attr == factory.name
        )
        if receivers["type(self)"]:
            return "type"
        if receivers["self.__class__"]:
            return "class"
        return "local"
    return None


def designs(base, inputs, passes):
    available = sorted(
        (k for k in inputs if passes[k] is not None),
        key=lambda k: (-passes[k], len(patch(base, inputs[k])), k),
    )
    trees = {}
    reasons = {}

    def put(label, path, suggestion, proof):
        new, meta = suggestion
        tree = {**base, path: new}
        key = sha(tree)
        trees[key] = tree
        reasons[label] = {"tree": key, "patch": sha(patch(base, tree)), **meta, **proof}

    for path, text in base.items():
        for rewrite, info in redirects(text):
            put("base", path, (rewrite, info), {})
            votes = {k: style for k in available if (style := factory_vote(inputs[k][path], info))}
            counted = Counter(v for v in votes.values() if v != "local")
            style = max(("type", "class"), key=lambda v: counted[v])
            if votes:
                put("pool", path, next(redirects(text, instance=style)), {"votes": votes})
                donor = next(iter(votes))
                selected = votes[donor] if votes[donor] != "local" else "type"
                put("single", path, next(redirects(text, instance=selected)), {"donor": donor})
            put("no-copy-guard", path, next(redirects(text, copy=False)), {})
            put("factories", path, next(redirects(text, constructors=False, copy=False)), {})
            put("class", path, next(redirects(text, instance="class")), {})

    attrs = {
        n.attr
        for text in base.values()
        for n in ast.walk(ast.parse(text))
        if isinstance(n, ast.Attribute)
    }
    for path, text in base.items():
        rules = set(child_rules(text))
        for rule in sorted(rules):
            votes = [
                k
                for k in available
                if inputs[k][path] != text and rule in child_rules(inputs[k][path])
            ]
            for dest, old in base.items():
                if dest == path:
                    continue
                for new in distribute(old, rule, attrs):
                    put("base", dest, new, {})
                    if votes:
                        put("pool", dest, new, {"votes": votes})
                        put("single", dest, new, {"donor": votes[0]})
                    put(
                        "no-eligibility",
                        dest,
                        next(distribute(old, rule, attrs, eligible=False)),
                        {},
                    )
    require({"pool", "base", "single"} <= reasons.keys(), "insufficient evidence")
    return reasons, trees


def prepare(case, measure):
    begin = timer()
    folder = FOLDER / case
    info, base, inputs = load(case)
    results = {k: read(folder / "public" / (k + ".json")) for k in info["trees"]}
    require(all(k == v["tree"] for k, v in results.items()), "mismatched input")
    passes = {k: sum(v["checks"].values()) if "checks" in v else None for k, v in results.items()}
    start = timer()
    reasons, trees = designs(base, inputs, passes)
    planning = spent(start)
    plan = {
        "observations": sha(results),
        "reasons": reasons,
        "task": sha(info),
        "drivers": {
            p: sha((ROOT / p).read_bytes())
            for p in ("receiver_rules.py", "receiver_lift.py", "receiver_pool.py")
        },
    }
    d = folder / "lift"
    d.mkdir(exist_ok=True)
    pin(d / "plan.json", plan)
    require(not set(trees) & set(results), "existing answer")
    for key, tree in trees.items():
        file = d / (key + ".patch")
        if not file.exists() and not measure:
            file.write_bytes(patch(base, tree))
        require(file.read_bytes() == patch(base, tree), "review changed")
        pin(folder / "trees" / (key + ".json"), tree)
    if not (d / "timing.json").exists():
        atomic(d / "timing.json", {"planning": planning, "prepare": spent(begin)})
    print(case, sha(plan), [(k, v["tree"][:8]) for k, v in reasons.items()], flush=True)
    if not measure:
        return
    for key, tree in trees.items():
        file = d / (key + ".json")
        if not file.exists():
            start = timer()
            with checkout(case, tests=False) as root, interpreter(case):
                r = run_candidate(root, base, tree, lambda: run(case, root, FIXTURE))
            r.pop("tail", None)
            atomic(file, {**r, "charge": spent(start)})
        r = read(file)
        require(
            key == r["tree"] and r["patch"] == sha(patch(base, tree)), "different generated patch"
        )
        print(
            case,
            key[:10],
            sum(r.get("checks", {}).values()),
            r.get("error"),
            round(r["charge"]["seconds"], 2),
            flush=True,
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("step", choices=["prepare", "measure"])
    a = p.parse_args()
    for case in TASKS:
        prepare(case, a.step == "measure")
