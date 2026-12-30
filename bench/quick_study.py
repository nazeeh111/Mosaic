"""Compare total paid proposals when whole-history replay is expensive."""

from __future__ import annotations

import argparse
from collections import Counter
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

from mosaic import quick
from mosaic.edits import Space
from mosaic.engine import solve
from mosaic.separation import hypotheses

from .evidence import ROOT, read, require, sha
from .kernels import MANIFEST, Kernel, evaluate, function
from .learned_order_inputs import PINS, Transfer
from .relation_study import spent, timer
from .separation import Replay
from .study import atomic
from .verify_fresh import RESULTS, read_gz, write

ARMS = ("quick", "joined", "flat", "index", "unsplit", "adaptive", "mapped", "full")
BUDGET = 64
COHORTS = {"libraries": 387001, "utilities": 390001}
PUBLIC = RESULTS / "quick-search.json.gz"
GRADE = RESULTS / "quick-grade.json.gz"
SEP = "\n\n# ----\n\n"


def without_questions(*args, **kwargs):
    tables, possible, _, anchors = hypotheses(*args, **kwargs)
    return tables, possible, 0, anchors


def combine(tree):
    return {"module.py": SEP.join(tree[k] for k in sorted(tree))}


def restore(tree, paths):
    parts = tree["module.py"].split(SEP)
    require(len(parts) == len(paths), "changed module boundaries")
    return dict(zip(sorted(paths), parts, strict=True))


class Trial(Replay):
    def mapped(self, space, names, rows, unknown, seen, streams):
        """Control with privileged knowledge of the test assignment."""
        out = 0
        for i, path in enumerate(self.order):
            group = space.paths[path]
            passed = next((m & group for m, v in rows.items() if v & (1 << i)), None)
            if passed is None:
                old = {m & group for m in rows}
                passed = next((m for m in streams[group] if m not in old), 0)
            out |= passed
        if out not in seen and space.valid(out):
            return out, {"arm": "mapped"}
        return None

    def choose(self, arm):
        merged = arm in ("joined", "flat")
        method = "separate" if arm == "full" else "quick"
        modify = nullcontext()
        if arm == "flat":
            modify = patch.object(quick, "regions", lambda space, path, g: [g])
        if arm == "index":
            order = quick.order
            modify = patch.object(quick, "order", lambda sp, g, v: order(sp, g, Counter()))
        if arm == "unsplit":
            modify = patch.object(quick, "hypotheses", without_questions)
        if arm == "adaptive":
            modify = patch.object(quick, "propose", lambda *a: None)
        if arm == "mapped":
            modify = patch.object(quick, "propose", self.mapped)
        chain = []
        wait = Counter()

        def check(tree, role):
            start = timer()
            key = self.query(restore(tree, self.order) if merged else tree)
            chain.append(key)
            wait.update(spent(start))
            return {"passed": self.programs[key]["score"]}

        start = timer()
        trees = list(self.inputs.values())
        if merged:
            trees = list(map(combine, trees))
        space = Space(trees[0], trees[1:])
        names = [f"t{i}" for i in range(len(self.order) + 1)]
        with modify:
            out = solve(space, names, check, budget=BUDGET, method=method, seed=self.seed)
        plan = {k: max(0, v - wait[k]) for k, v in spent(start).items()}
        tested = len(trees) if arm == "full" else 1
        require(
            len(chain) == len(set(chain)) == tested + out["attempts"],
            "excess or repeated proposals",
        )
        require(chain[:tested] == list(self.inputs)[:tested], "initial observations")
        winner = chain[-1] if out["winner"] is not None else None
        require(
            (winner is not None) == (self.programs[chain[-1]]["score"] == self.target),
            "wrong winner",
        )
        return {"chain": chain, "winner": winner, "plan": plan}

    def collect(self):
        results = {arm: self.choose(arm) for arm in ARMS}
        return {
            "inputs": list(self.inputs),
            "visits": self.visits,
            "order": self.order,
            "modules": [k.name for k in self.modules],
            "generation": self.generation,
            "arms": results,
            "programs": self.programs,
            "cache": self.cache,
        }

    def recheck(self, row):
        require(
            row["inputs"] == list(self.inputs)
            and row["visits"] == self.visits
            and row["order"] == self.order,
            "worker drift",
        )
        for cache, saved in zip(self.cache, row["cache"], strict=True):
            cache.update(saved)
        keys = set()
        for arm in ARMS:
            replay = self.choose(arm)
            require(
                all(replay[k] == row["arms"][arm][k] for k in ("winner", "chain")),
                "decision mismatch",
            )
            if replay["winner"]:
                keys.add(replay["winner"])
        require(self.programs == row["programs"], "program drift")
        checks = {}
        env = {}
        for k in self.modules:
            env.update(k.env)
        for key in sorted(keys):
            start = timer()
            tree = self.trees[key]
            require(sha(tree) == key, "missing grade program")
            module = combine(tree)["module.py"]
            scope = env.copy()
            exec(compile(module, "integrated.py", "exec"), scope)  # noqa: S102
            answers = []
            for path, k in zip(self.order, self.modules, strict=True):
                require(len(k.private) == 64, "missing test examples")
                actual = function(tree[path], k.fn, k.env)
                masks = [
                    sum(
                        int(evaluate(fn, args) == expected) << i
                        for i, (args, expected) in enumerate(k.private)
                    )
                    for fn in (actual, scope[k.fn])
                ]
                answers.append(masks)
            checks[key] = {"answers": answers, "module": sha(module.encode()), "cost": spent(start)}
        return {
            "checks": checks,
            "original": sha({p: k.text for p, k in zip(self.order, self.modules, strict=True)}),
        }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=["search", "grade"])
    p.add_argument("directory", type=Path)
    p.add_argument("--public", type=Path, default=PUBLIC)
    a = p.parse_args()
    grade = a.stage == "grade"
    prior = read_gz(a.public) if grade else None
    folder = a.directory / a.stage
    folder.mkdir(exist_ok=True, parents=True)
    start = timer()
    cases = {
        "libraries": {n: Transfer(n, grade=grade) for n in PINS},
        "utilities": {n: Kernel(n) for n in read(MANIFEST)},
    }
    setup = spent(start)
    pin = {
        "budget": BUDGET,
        "seeds": COHORTS,
        "arms": list(ARMS),
        "files": {
            path: sha((ROOT.parent / path).read_bytes())
            for path in (
                "bench/quick_study.py",
                "bench/separation.py",
                "bench/kernels.py",
                "bench/kernels.json",
                "bench/learned_order_inputs.py",
                "bench/learned_order_inputs.json",
                "mosaic/quick.py",
                "mosaic/separation.py",
                "mosaic/engine.py",
                "mosaic/edits.py",
                "mosaic/search.py",
            )
        },
    }
    if grade:
        require(pin == prior["pin"], "different search")
    meta = folder / "plan.json"
    if not meta.exists():
        atomic(meta, {"pin": pin, "setup": setup, "public": sha(prior) if grade else None})
    data = read(meta)
    require(
        data["pin"] == pin and data["public"] == (sha(prior) if grade else None), "different plan"
    )
    rows = {}
    for cohort, first in COHORTS.items():
        for seed in range(first, first + 12):
            key = f"{cohort}-{seed}"
            path = folder / (key + ".json")
            if not path.exists():
                start = timer()
                trial = Trial(cases[cohort], seed, 2)
                row = trial.recheck(prior["rows"][key]) if grade else trial.collect()
                atomic(path, {**row, "cost": spent(start)})
            r = rows[key] = read(path)
            print(
                key,
                round(r["cost"]["seconds"], 1),
                {k: len(v["chain"]) - 1 for k, v in r.get("arms", {}).items() if v["winner"]},
                flush=True,
            )
    result = {**data, "rows": rows}
    dest = a.directory / (GRADE if grade else PUBLIC).name
    if not dest.exists():
        write(dest, result)
    require(result == read_gz(dest), "changed receipts")
    print(sha(result))


if __name__ == "__main__":
    main()
