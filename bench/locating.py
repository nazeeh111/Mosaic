"""Freeze the longer equal-budget study before the reserved examples are graded."""

from __future__ import annotations

import argparse
from functools import partial
from pathlib import Path
from unittest.mock import patch

from mosaic import engine
from mosaic.separation import locate

from . import separation as prior
from .evidence import ROOT, read, require, sha
from .learned_order_inputs import PINS, Transfer
from .relation_study import spent, timer
from .study import atomic
from .verify_fresh import RESULTS, read_gz, write

BUDGET = 48
SEEDS = {"development": 381001, "fresh": 384001}
PUBLIC = RESULTS / "locating-search.json.gz"
GRADE = RESULTS / "locating-grade.json.gz"
ARMS = ("copy", "scoped", "indexed", "adaptive", "paired", "v1", "undivided", "automatic")


class Trial(prior.Replay):
    def choose(self, arm):
        def solve(*args, **kw):
            kw["budget"] = BUDGET
            kw["separation_version"] = 1 if arm == "v1" else 2
            report = engine.solve(*args, **kw)
            steps.extend(r["decision"] for r in report["trace"] if r["role"] == "search")
            return report

        steps = []
        schedule = partial(locate, questions=False) if arm == "undivided" else locate
        label = "automatic" if arm in ("v1", "undivided") else arm
        with (
            patch.object(prior, "solve", solve),
            patch.object(engine, "locate", schedule),
            patch.object(prior, "CAP", BUDGET),
        ):
            row = super().choose(label)
        if arm != "copy":
            require(len(steps) == len(row["trials"]), "missing decision")
        row["splits"] = [
            [i, s["alternatives"], s["positive_choices"]]
            for i, s in enumerate(steps, 1)
            if s.get("arm") == "locate" and "check" in s
        ]
        return row

    def public(self):
        with patch.object(prior, "ARMS", ARMS):
            return super().public()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["search", "grade"])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--public", type=Path, default=PUBLIC)
    a = parser.parse_args()
    stage = a.folder / ("locating-" + a.stage)
    stage.mkdir(exist_ok=True, parents=True)
    grading = a.stage == "grade"
    original = read_gz(a.public) if grading else None
    start = timer()
    modules = {n: Transfer(n, grade=grading) for n in PINS}
    setup = spent(start)
    files = {
        p: sha((ROOT.parent / p).read_bytes())
        for p in (
            "bench/locating.py",
            "bench/separation.py",
            "bench/kernels.py",
            "bench/learned_order_inputs.py",
            "bench/learned_order_inputs.json",
            "mosaic/engine.py",
            "mosaic/edits.py",
            "mosaic/separation.py",
            "mosaic/search.py",
        )
    }
    plan = {
        "budget": BUDGET,
        "arms": list(ARMS),
        "files": files,
        "seeds": SEEDS,
        "public": sha(original) if grading else None,
    }
    f = stage / "pin.json"
    if not f.exists():
        atomic(f, {"plan": plan, "setup": setup})
    pin = read(f)
    require(
        plan == pin["plan"] and (not grading or original["pin"]["plan"]["files"] == files),
        "driver changed",
    )
    rows = {}
    for cohort, first in SEEDS.items():
        for seed in range(first, first + 12):
            key = f"{cohort}-{seed}"
            path = stage / (key + ".json")
            if not path.exists():
                start = timer()
                job = Trial(modules, seed, 2)
                data = job.grade(original["rows"][key]) if grading else job.public()
                atomic(path, {**data, "charge": spent(start)})
            row = read(path)
            rows[key] = row
            wins = [k for k, v in row.get("arms", {}).items() if v["winner"]]
            print(key, round(row["charge"]["seconds"], 2), wins, flush=True)
    data = {"pin": pin, "rows": rows}
    dest = a.folder / (GRADE.name if grading else PUBLIC.name)
    if not dest.exists():
        write(dest, data)
    require(read_gz(dest) == data, "record drift")
    print(dest.name, sha(data))


if __name__ == "__main__":
    main()
