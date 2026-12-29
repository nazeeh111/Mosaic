"""Combine complete independent public runs. Keep program identities and every outcome."""

from __future__ import annotations

import argparse
from pathlib import Path

from .collective import CAP, DATA_ID, METHODS, TEAMS, read, write
from .evidence import require


def compact(rows):
    first = next(iter(rows.values()))
    for row in rows.values():
        for key in ("id", "width", "base", "inputs", "groups"):
            require(row[key] == first[key], "public cohort mismatch")
    values = {}
    for row in rows.values():
        for key, v in row["measures"].items():
            require(values.setdefault(key, v) == v, "inconsistent public observations")
    keys = sorted(values)
    index = {k: i for i, k in enumerate(keys)}
    order = [
        *TEAMS,
        "failed",
        *sorted((k for k in first["groups"] if k.startswith("pair-")), key=lambda k: int(k[5:])),
    ]
    require(set(order) == first["groups"].keys(), "missing group")
    plans = {}
    for method, row in rows.items():
        chosen = row["decisions"]
        require(chosen.keys() == set(order), "missing decision")
        trials = []
        for group in order:
            d = chosen[group]
            if "selected" not in d:
                require(d["status"] in {"insufficient", "passing-input"}, "group status")
                trials.append(d["status"])
                continue
            require(d["repeat"] == values[d["selected"]], "witness replay failed")
            require(
                (d["status"] == "proposed") == (d["repeat"][0] == (1 << row["width"]) - 1),
                "public choice",
            )
            op = d["operation"]
            if op:
                op = [op[0], index[op[1]], index[op[2]]]
            trials.append(
                [[index[k] for k in d["trials"]], index[d["selected"]], d["scope"], op, d["wall"]]
            )
        plans[method] = trials
    return {
        "id": first["id"],
        "width": first["width"],
        "base": index[first["base"]],
        "inputs": [
            [index[k], v] for k, v in sorted(first["inputs"].items(), key=lambda t: t[1][0])
        ],
        "keys": keys,
        "values": [values[k] for k in keys],
        "pools": [[index[k] for k in first["groups"][g]] for g in order],
        "plans": plans,
    }


def pack(folder):
    meta = read(folder / "panel.json.gz")
    require(
        meta["data"] == DATA_ID
        and meta["teams"] == TEAMS
        and meta["budget"] == CAP
        and meta["methods"] == list(METHODS),
        "trial protocol",
    )
    reports = {m: read(folder / f"{m}.json.gz") for m in METHODS}
    require(all(r["method"] == m for m, r in reports.items()), "method order")
    times = {m: r["time"] for m, r in reports.items()}
    episodes = zip(*(r["rows"] for r in reports.values()), strict=True)
    return {
        "panel": meta,
        "time": times,
        "total": read(folder / "total.json.gz"),
        "cases": [compact(dict(zip(METHODS, group, strict=True))) for group in episodes],
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("dest", type=Path)
    args = p.parse_args()
    write(args.dest, pack(args.folder))
