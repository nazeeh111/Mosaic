"""Compare policies after the same counterexample, including the cost of misses."""

from __future__ import annotations

import argparse
import resource
import subprocess
import time
from pathlib import Path

from mosaic.audit import audit
from mosaic.control import certify, resume_point
from mosaic.engine import recover
from mosaic.extension import extend
from mosaic.ledger import Ledger
from mosaic.workspace import digest

from .evidence import read
from .expand import pin
from .native import HERE, apply_bytes, checkout, python, upstream_diff
from .sources import DATA, manifest, prepare
from .study import atomic

ARMS = ("adaptive", "paired", "consensus", "whole", "additive", "random", "evolve")
CASE = "15103"


def start():
    child = resource.getrusage(resource.RUSAGE_CHILDREN)
    return time.monotonic(), time.process_time() + child.ru_utime + child.ru_stime


def elapsed(before):
    now = start()
    return {"wall": now[0] - before[0], "cpu": now[1] - before[1]}


def decision(source, prior, added, out, method, expanded):
    name = method + ("-expanded" if expanded else "-original")
    state = out / name
    path = out / (name + ".json")
    if path.exists():
        data = read(path)
        with Ledger(state) as child:
            if digest(child.report(child.latest())) != data["report"]:
                raise ValueError("changed completed trial")
        return name, data
    if state.exists():
        raise ValueError(f"partial measurement in {state}, inspect before repeating")
    clock = start()
    inherited = extend(source, prior, added, state)
    extension = elapsed(clock)
    with Ledger(state) as child:
        clock = start()
        report, folder = recover(
            child, budget=12, method=method, seed=378, reuse=True, propagate=expanded
        )
        search = elapsed(clock)
        clock = start()
        if not audit(child, folder / "report.json")["decision_replay"]:
            raise ValueError("could not replay decision")
        missing = None
        if report["residual"] and report["status"] != "inconclusive":
            _, card = resume_point(child, folder / "next.json")
            missing = {
                "preserve": card["preserve"],
                "missing": card["missing"],
                "scope": card["scope"],
            }
        row = {
            "report": digest(report),
            "task": report["task"],
            "source": inherited["source"],
            "status": report["status"],
            "tree": report.get("tree"),
            "patch": report.get("patch_sha256"),
            "residual": missing,
            "attempts": report["attempts"],
            "first": report["first_hit"],
            "cost": report["cost"],
            "extension": extension,
            "search": search,
            "audit_and_handoff": elapsed(clock),
            "trials": [
                [r["tree"], r["role"], r["passed"], r["unknown"], r["cached"]]
                for r in report["trace"]
            ],
        }
        atomic(path, row)
        print(name, row["status"], row["attempts"], missing and missing["missing"], flush=True)
        return name, row


def compare(parent, out):
    out.mkdir(parents=True, exist_ok=True)
    prepare(manifest(expanded=True), CASE)
    gate = [python(CASE), "-I", "-B", str(HERE / "markup_check.py"), ".", str(DATA / "deps")]
    identity = {
        p.name: digest(p.read_bytes())
        for p in [
            Path(__file__),
            HERE / "markup_check.py",
            *sorted((HERE.parent / "mosaic").glob("*.py")),
        ]
    }
    with Ledger(parent / "initial") as source:
        prior = source.state / "results" / source.latest() / "report.json"
        initial = source.report(source.latest())
        observed = read(parent / "initial-certify.json")["result"]
        if (
            observed["report"] != digest(initial)
            or observed["status"] != "rejected"
            or not all(
                i["checks"] == {"upstream": True, "upstream_and_grid": False}
                for i in observed["confirmations"]
            )
        ):
            raise ValueError("expected the rejected first decision")
        added = read(parent / "added.json")
        pin(
            out / "identity.json",
            {"files": identity, "prior": digest(initial), "gate": gate, "additional": added},
        )
        decisions = dict(
            decision(source, prior, added, out, method, flag)
            for method in ARMS
            for flag in (True, False)
        )
    pin(out / "sealed.json", decisions)

    def control(label, payload):
        with checkout(CASE, tests=False) as root:
            if payload:
                apply_bytes(root, payload)
            clock = start()
            p = subprocess.run(
                gate,
                cwd=root,
                capture_output=True,
                check=True,
                timeout=600,
                env={"HOME": str(root), "TZ": "UTC", "LANG": "C", "LC_ALL": "C"},
            )
            values = p.stderr.decode().strip().splitlines()[-1].split()
            if values[-1] != "280":
                raise ValueError("incomplete markup grid")
            return {"label": label, "matches": int(values[0]), **elapsed(clock)}

    controls = out / "controls.json"
    if not controls.exists():
        atomic(
            controls,
            [
                control("reference", upstream_diff(CASE, False)),
                control("base", None),
                control("rejected", prior.with_name("solution.patch").read_bytes()),
            ],
        )
    ref, base, rejected = read(controls)
    print("controls", ref, base, rejected, flush=True)
    if ref["matches"] != 280 or max(base["matches"], rejected["matches"]) >= 280:
        raise ValueError("comparison needs a passing reference and two failures")
    results = {}
    for name, data in decisions.items():
        if data["first"] is None:
            continue
        path = out / (name + ".gate.json")
        if not path.exists():
            clock = start()
            with Ledger(out / name) as ledger:
                report = ledger.state / "results" / ledger.latest() / "report.json"
                spec = {
                    k: v for k, v in ledger.ws.spec.items() if k not in {"checks", "defer", "probe"}
                }
                result = certify(
                    ledger, report, {**spec, "probe": {"names": ["markup"], "argv": gate}}
                )
                if result["report"] != data["report"] or result["status"] == "inconclusive":
                    raise ValueError("bad certification")
            atomic(path, {"receipt": result, **elapsed(clock)})
        results[name] = read(path)
        print(name, results[name]["receipt"]["new_over_failed_pool"], flush=True)
    pin(out / "grades.json", results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parent", type=Path, default=DATA / "interfaces" / CASE)
    parser.add_argument("--out", type=Path, default=DATA / "extended")
    args = parser.parse_args()
    compare(args.parent, args.out)
