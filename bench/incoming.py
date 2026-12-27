"""One prospective first move on each enlarged historical pool, no change to earlier results."""

from __future__ import annotations

import json
import time
from pathlib import Path

from mosaic.edits import Space
from mosaic.workspace import digest

from .agreement import propose
from .evidence import gate, read, save
from .native import checkout
from .probes import NAMES
from .sources import (
    DATA,
    EXPANSION,
    HISTORICAL,
    TRANSFER,
    build_pool,
    candidates,
    manifest,
    prepare,
)
from .study import Measurements, atomic

HERE = Path(__file__).resolve().parent
CASE_LIST = (*HISTORICAL, *TRANSFER)


def previous():
    for name in ("production", "transfer"):
        for line in (HERE / "results" / f"{name}.jsonl").read_bytes().splitlines():
            item = json.loads(line)
            yield item["instance"].split("-")[-1], item


def evaluate(case, pin, pool, earlier):
    folder = DATA / "incoming" / case
    folder.mkdir(exist_ok=True, parents=True)
    prepare(pin, case)
    identity = {
        "pin": digest(pin),
        "history": digest(earlier),
        "scripts": {
            name: digest((HERE / name).read_bytes())
            for name in (
                "agreement.py",
                "incoming.py",
                "probes.py",
                "native.py",
                "oracle.py",
                "sources.py",
            )
        },
        "engine": {
            path.name: digest(path.read_bytes())
            for path in sorted((HERE.parent / "mosaic").glob("*.py"))
        },
    }
    if (folder / "identity.json").exists() and read(folder / "identity.json") != identity:
        raise ValueError("experiment identity changed")
    atomic(folder / "identity.json", identity)
    result = folder / "summary.json"
    if result.exists():
        return read(result)
    measures = Measurements(case, folder)
    primary = None
    with checkout(case, tests=False) as root:
        base, inputs = build_pool(case, root, pool)
        measures.base = base
        if digest(base) != earlier["base"] or earlier["pool"] != {
            name: pool[name] for name in earlier["pool"]
        }:
            raise ValueError("source or eligibility drift")
        prior = {row["tree"]: row for row in earlier["probes"]}
        old = {v["tree"] for v in earlier["pool"].values() if "tree" in v}
        negative = measures.observe(root, base, "probe")
        if negative["bits"] != prior[digest(base)]["bits"]:
            raise ValueError("negative control drift")
        unique = {digest(t): t for t in inputs.values()}
        samples = {
            key: prior[key] if key in old else measures.observe(root, t, "probe")
            for key, t in unique.items()
        }
        started = time.perf_counter()
        space = Space(base, list(unique.values()))
        target = (1 << len(NAMES[case])) - 1
        rows = {mask: samples[k]["bits"] for k, mask in zip(unique, space.originals, strict=True)}
        mask = propose(space, rows, target)
        seconds = time.perf_counter() - started
        new_program = None
        if mask is not None:
            new_program = space.render(mask)
            if digest(new_program) in set(unique) | {digest(base)}:
                raise ValueError("not a new program")
            primary = measures.observe(root, new_program, "probe")
        if primary and primary["bits"] == target:
            status = "nominated"
        elif primary:
            status = "probe_failed"
        elif target in rows.values():
            status = "passing_input"
        else:
            status = "abstain"
        report = {
            "identity": digest(identity),
            "case": case,
            "pool": pool,
            "previous": len(old),
            "distinct": len(unique),
            "added": len(set(unique) - old),
            "target": target,
            "status": status,
            "inputs": {k: s["bits"] for k, s in samples.items()},
            "extra": int(primary is not None),
            "planner_s": seconds,
            "tree": primary["tree"] if primary else None,
            "bits": primary["bits"] if primary else None,
        }
        observations = [negative, *samples.values()] + ([primary] if primary else [])
        report["probe_s"] = sum(o["seconds"] for o in observations)
        report["child_cpu_s"] = sum(o["cpu"] for o in observations)
        report["reused_s"] = sum(samples[k]["seconds"] for k in old)
        atomic(folder / "sealed.json", report)
    if status == "nominated":
        entry = {"solution": primary["tree"], "status": "recovered", "cpu": report["child_cpu_s"]}
        measures.audit(inputs, [entry])
        report.update(
            accepted=entry["accepted"],
            novel=entry["novel"],
            gate_s=entry["audit_seconds"],
            audited_cpu_s=entry["audited_cpu"],
            gates={k: gate(v) for k, v in measures.tests.items()},
        )
    atomic(result, report)
    return report


def main():
    pin = manifest(expanded=True)
    histories = dict(previous())
    if set(histories) != set(CASE_LIST) or set(EXPANSION) & set(CASE_LIST):
        raise ValueError("wrong population")
    records = []
    for case, pool in candidates(pin, CASE_LIST).items():
        row = evaluate(case, pin, pool, histories[case])
        print(case, row["added"], row["status"], row.get("novel"), flush=True)
        records.append(row)
    save(DATA / "incoming.jsonl", records, lines=True)


if __name__ == "__main__":
    main()
