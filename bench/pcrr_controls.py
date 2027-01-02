"""Verify the entire local cohort before restricting the search to opposite outcomes."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

from .evidence import ROOT, read, require, save, sha
from .pcrr_run import LOCK, classify, inputs, roster


def controls(folder, key, task, *, group="cal-a"):
    st, root, common, programs = inputs(folder, key, task)
    rows = {}
    for oid in programs:
        item = read(folder / group / key / (oid + ".json"))
        require(
            item["identity"]
            == sha(
                [
                    st,
                    common,
                    oid,
                    sha((ROOT / "pcrr_probe.py").read_bytes()),
                    sha((ROOT / "pcrr_run.py").read_bytes()),
                ]
            ),
            "control identity",
        )
        row = rows[oid] = item["result"]
        require("error" not in row and not row["skipped"], "incomplete full control")
        require(sorted(st["paths"]) == row["loaded"], "unobserved production module")
        require(
            row["labels"].keys() == row["passed"].keys()
            and all(type(v) is bool for v in row["passed"].values())
            and sorted(k for k, ok in row["passed"].items() if not ok) == sorted(row["failed"]),
            "unscored checks",
        )
    require(set(st["states"]) == set(task["states"]), "different pool")
    return st, root, common, programs, rows


def pairs(st, rows, task):
    """Coalesce byte-identical programs for one repository commit and contract."""
    before = rows[st["base"]]
    for oid, after in sorted(rows.items()):
        if oid == st["base"]:
            continue
        aliases = sorted(k for k, row in st["states"].items() if row.get("tree") == oid)
        require(aliases, "unnamed program")
        yield oid, aliases, classify(task, before, after)


def public(common, findings, before, after):
    """Select only tests where the versions disagree, expanded to whole benchmark labels."""
    require(findings["status"] == "reproduced", "not a reproduced regression")
    checks = set(findings["base_fail"] + findings["regressions"])
    labels = {before["labels"][n] for n in checks}
    mapping = {k: v for k, v in before["labels"].items() if v in labels}
    require(
        set(before["failed"]) | set(after["failed"]) == checks <= set(mapping)
        and set(before["failed"]).isdisjoint(after["failed"]),
        "missing opposing check",
    )
    return (
        {**common, "names": [n for n in common["names"] if n in labels]},
        mapping,
        [{n: row["passed"][n] for n in mapping} for row in (before, after)],
    )


def summarize(folder):
    roster_by_id = roster(folder / "data")
    programs, submissions, affected, calls = Counter(), Counter(), set(), []
    cases = {}
    for key in sorted(LOCK):
        task = roster_by_id[key]
        st, _, common, _, rows = controls(folder, key, task)
        before = rows[st["base"]]
        calls.extend(row["time"] for row in rows.values())
        require(len(rows) == 1 + len({q["tree"] for q in st["states"].values()}), "unapplied")
        versions = {}
        for oid, aliases, c in pairs(st, rows, task):
            status = c["status"]
            programs[status] += 1
            submissions[status] += len(aliases)
            after = rows[oid]
            rec = {
                "states": aliases,
                "omitted": [st["states"][k]["omitted"] for k in aliases],
                "status": status,
                "time": after["time"],
                "failed": len(after["failed"]),
                "verdicts": sha(after["passed"]),
                "regressions": len(c["regressions"]),
                "unfixed": len(c["unfixed"]),
            }
            if status == "reproduced":
                affected.add(key)
                _, mapping, _ = public(common, c, before, after)
                rec.update(public=len(mapping), reserve=len(before["passed"]) - len(mapping))
            versions[oid] = rec
        cases[key] = {
            "base": st["base"],
            "time": before["time"],
            "failed": len(before["failed"]),
            "verdicts": sha(before["passed"]),
            "roster": sha(before["labels"]),
            "checks": len(before["passed"]),
            "versions": versions,
        }
    return {
        "summary": {
            "tasks": len(cases),
            "submissions": dict(submissions),
            "programs": dict(programs),
            "reproduced_tasks": len(affected),
            "processes": len(calls),
            **{k: round(sum(row[k] for row in calls), 6) for k in ["wall", "cpu"]},
        },
        "cases": cases,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("--output", type=Path)
    args = p.parse_args()
    data = summarize(args.root.resolve())
    print(data["summary"])
    print(
        "empty reserves",
        sum(r.get("reserve") == 0 for c in data["cases"].values() for r in c["versions"].values()),
    )
    if args.output:
        if args.output.exists():
            require(read(args.output) == data, "changed controls")
        else:
            save(args.output, data)
