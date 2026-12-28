"""Rebuild local visitor rewrites from submitted patches, then run them in isolation."""

import argparse
import time
from pathlib import Path

from mosaic.workspace import digest

from .evidence import read, require
from .native import apply_bytes, checkout, run
from .native import read as sources
from .sources import CASES, DATA, build_pool, candidates, manifest, prepare
from .study import atomic, patch
from .verify_transfer import RESULTS, rows
from .visitors import fragments, render

HERE = Path(__file__).resolve().parent
CASE = "14248"


def inputs(case):
    study = (
        "production"
        if case in CASES and case not in ("14248", "16597", "12406", "14631")
        else "transfer"
    )
    record = next(
        r for r in rows(RESULTS / (study + ".jsonl")) if r["instance"].endswith("-" + case)
    )
    pin = manifest()
    prepare(pin, case)
    with checkout(case, tests=False) as repo:
        base, trees = build_pool(case, repo, candidates(pin, [case])[case])
    expected = {v["tree"] for v in record["pool"].values() if "tree" in v}
    trees = {digest(t): t for t in trees.values()}
    require(digest(base) == record["base"] and expected == set(trees), "changed inputs")
    return record, base, trees


def plan(dest):
    start = time.monotonic()
    record, base, trees = inputs(CASE)
    after = time.monotonic()
    parts = fragments(base, trees)
    require(parts and len(parts) <= 8, "unexpected fragment count")
    candidates = {
        "joint": parts,
        "children": [x for x in parts if x.role == "child"],
        "parents": [x for x in parts if x.role != "child"],
    }
    for i, part in enumerate(parts):
        candidates["without-" + str(i)] = [x for x in parts if x != part]
    for owner in sorted({x.owner for x in parts}):
        candidates["withdraw-" + owner[:8]] = fragments(
            base, {k: v for k, v in trees.items() if k != owner}
        )
    generation = time.monotonic() - after
    records = {}
    for label, items in candidates.items():
        tree = render(base, items)
        key = digest(tree)
        data = patch(base, tree)
        output = dest / (key + ".patch")
        if not output.exists():
            output.write_bytes(data)
        require(output.read_bytes() == data, "changed proposal")
        records[label] = {
            "tree": key,
            "patch": digest(data),
            "use": [parts.index(x) for x in items],
        }
        print(label, key[:12], len(data), flush=True)
    recipe = [
        {
            **{k: v for k, v in vars(x).items() if k != "source"},
            "replacement": digest(x.source.encode()),
        }
        for x in parts
    ]
    plan = {
        "original": digest(record),
        "base": record["base"],
        "inputs": list(trees),
        "parts": recipe,
        "proposals": records,
        "setup": after - start,
        "generation": generation,
        "version": digest((HERE / "visitors.py").read_bytes()),
    }
    name = dest / "plan.json"
    if name.exists():
        old = read(name)
        require(
            {**plan, "setup": old["setup"], "generation": old["generation"]} == old,
            "different plan",
        )
    else:
        atomic(name, plan)


def grade(case, dest, label, item, mode, tag):
    verdict = dest / (tag + "-" + item["tree"] + ".json")
    if not verdict.exists():
        delta = (dest / (item["tree"] + ".patch")).read_bytes()
        require(digest(delta) == item["patch"], "changed delta")
        t = time.monotonic()
        with checkout(case, tests=mode == "oracle") as repo:
            if delta:
                apply_bytes(repo, delta)
            require(digest(sources(repo, case)) == item["tree"], "different tree")
            obs = run(case, repo, mode)
            require(digest(sources(repo, case)) == item["tree"], "mutated program")
        obs.update(tree=item["tree"], patch=item["patch"], stage=tag, elapsed=time.monotonic() - t)
        atomic(verdict, obs)
    obs = read(verdict)
    require(
        (obs["tree"], obs["patch"], obs["stage"]) == (item["tree"], item["patch"], tag),
        "wrong grade",
    )
    print(
        label,
        tag,
        item["tree"][:10],
        obs.get("bits", obs.get("passed")),
        obs.get("executed"),
        str(obs.get("error", ""))[-160:],
        flush=True,
    )
    return obs


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=["prepare", "public", "gate", "scan"])
    p.add_argument("--out", type=Path, default=DATA / "visitor" / "trial")
    args = p.parse_args()
    dest = args.out
    dest.mkdir(parents=True, exist_ok=True)
    if args.stage == "prepare":
        plan(dest)
        return
    if args.stage == "scan":
        for item in rows(RESULTS / "production.jsonl") + rows(RESULTS / "transfer.jsonl"):
            case = item["instance"].rsplit("-", 1)[1]
            path = dest / (case + "-scan.json")
            if not path.exists():
                t = time.monotonic()
                prior, base, trees = inputs(case)
                stamp = time.monotonic()
                found = fragments(base, trees)
                atomic(
                    path,
                    {
                        "case": case,
                        "trial": digest(prior),
                        "inputs": len(trees),
                        "matches": len(found),
                        "generation": time.monotonic() - stamp,
                        "setup": stamp - t,
                    },
                )
            print(case, read(path)["matches"], flush=True)
        return
    data = read(dest / "plan.json")
    require(data["version"] == digest((HERE / "visitors.py").read_bytes()), "different generator")
    plans = data["proposals"]
    joint = plans["joint"]
    if args.stage == "public":
        score = grade(CASE, dest, "joint", joint, "probe", "probe")
        answer = joint["tree"] if score.get("bits") == 127 else None
        selection = {
            "answer": answer,
            "proposal": joint["tree"],
            "plan": digest(data),
            "first": digest(score),
        }
        seal = dest / "selection.json"
        if not seal.exists():
            atomic(seal, selection)
        require(read(seal) == selection, "selection drift")
        for name, item in plans.items():
            if name != "joint":
                grade(CASE, dest, name, item, "probe", "probe")
    else:
        decision = read(dest / "selection.json")
        require(decision["plan"] == digest(data), "changed plan")
        for name in ("joint", *[k for k in plans if k != "joint"]):
            outcome = grade(CASE, dest, name, plans[name], "oracle", "gate")
            if outcome.get("passed"):
                grade(CASE, dest, name, plans[name], "oracle", "repeat")


if __name__ == "__main__":
    main()
