"""Compare six fixed methods on all locally reproduced transfer states."""

from __future__ import annotations

import argparse
import concurrent.futures
from pathlib import Path

from mosaic.edits import Space
from mosaic.engine import solve
from mosaic.preservation import trials

from .evidence import ROOT, require, sha
from .pcrr_controls import pairs, public, roster
from .pcrr_observe import LOCK, controls, execute
from .pcrr_search import BASELINES, BUDGET, SEED, Search
from .pcrr_structure import structural

METHODS = (*BASELINES, "structure", "cuts", "points")


class Study(Search):
    def measure(self, tree, role, *, profile=None):
        code = None
        if profile:
            code = sha(
                [
                    sha((ROOT.parent / "mosaic" / p).read_bytes())
                    for p in ("context_probe.py", "point_probe.py")
                ]
            )
        return super().measure(tree, role, profile=profile, version=code, execute=execute)


class MeasurementError(Exception):
    pass


def technique(session, method):
    if method == "structure":
        return structural(session, method)
    return intervention(session, method)


def intervention(session, method):
    def profile(tree, spec):
        row, r = session.measure(
            tree, "profile", profile={"sites": spec, "points": method != "cuts"}
        )
        if row["passed"] != session.controls[session.b]:
            raise MeasurementError
        return {"checks": r["passed"], "hits": r["profile"]}, {
            "call": row["call"],
            "digest": sha(r["profile"]),
        }

    def observe(tree, role):
        oid = sha(tree)
        if oid in session.controls:
            return {"passed": session.controls[oid]}
        return {"passed": session.query(tree, {"stage": role})}

    try:
        if method == "cuts":
            info = {"version": 1}
            for tree, why in trials(
                (session.base, session.donor),
                session.controls[session.a],
                session.controls[session.b],
                session.names,
                profile,
                info,
            ):
                session.query(tree, why)
                if session.answer or len(session.used) >= BUDGET:
                    break
            session.skips.extend(info.get("skipped", []))
            return info
        space = Space(session.base, [session.donor])
        result = solve(
            space,
            session.names,
            observe,
            method="preserve",
            context=profile,
            seed=SEED,
            budget=BUDGET,
            reduce=False,
            screen_python=True,
            preservation_version=2,
        )
        require(result["attempts"] == len(session.used), "charge mismatch")
        winner = result["winner"]
        require(
            (sha(space.render(winner)) if winner is not None else None) == session.answer, "winner"
        )
        meta = result.get("preservation", {})
        session.skips.extend(meta.get("skipped", []))
        trace = {r["tree"]: r["decision"] for r in result["trace"]}
        for r in session.trace:
            if r["role"] == "proposal":
                r["decision"] = trace[r["tree"]]
        return {**meta, "end": result["status"]}
    except MeasurementError:
        return {"end": "profile_mismatch"}


def run(root, key, task, calibration, out, replay):
    state, repo, trees, common, rows = controls(root, key, task, calibration, replay=True)
    if not rows:
        return
    folder = out / key
    (folder / "calls").mkdir(exist_ok=True, parents=True)
    a = state["base"]
    for b, ids, facts in pairs(state, rows, task):
        if facts["status"] != "reproduced":
            print("ineligible", key, ids, facts["status"], flush=True)
            continue
        req, labels, expect = public(common, facts, rows[a], rows[b])
        session = Study(repo, folder, req, labels, trees[a], trees[b], expect, replay)
        for method in METHODS:
            session.run(method, technique)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("calibration", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--jobs", type=int, default=2)
    p.add_argument("--replay", action="store_true")
    args = p.parse_args()
    root = args.root.resolve()
    tasks = roster(root / "data")
    with concurrent.futures.ProcessPoolExecutor(args.jobs) as group:
        work = [
            group.submit(
                run,
                root,
                k,
                tasks[k],
                args.calibration.resolve(),
                args.output.resolve(),
                args.replay,
            )
            for k in LOCK
        ]
        for task in work:
            task.result()
