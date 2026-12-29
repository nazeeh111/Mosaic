"""Replay the stream study on recorded observations. No services or compiler required."""

from __future__ import annotations

import argparse
import itertools
import json
import math
from collections import Counter

from .evidence import ROOT, read, require, sha
from .verify_fresh import RESULTS, read_gz

NAMES = ["initial", "ordinary", "prefix-hole", "prefix-read", "prefix-lag", "hole", "read", "lag"]
METHODS = {"terminal", "select", "adaptive", "paired", "additive", "whole", "random", "evolve"}
CASE = "redis__redis-13338"
RECORD = RESULTS / "redis-13338.json.gz"


def grid_specs(empty):
    for n, m, count in itertools.product((0,) if empty else (1, 3, 5), (3, 5), (1, 8)):
        deletions = (
            ((), (1,), (2,), (1, 2), (m,), (1, m), tuple(range(1, m + 1)))
            if empty
            else ((), (1,), (n,), (n + 1,), (n + m - 1,), (1, n + 1), tuple(range(1, n + 2)))
        )
        for holes in dict.fromkeys(deletions):
            yield [n, m, count, list(holes)]


def compare(records, reference, empty=False):
    """Check each returned sequence and compare every counter with the control."""
    delta = []
    for i, (spec, obs, expected) in enumerate(
        zip(grid_specs(empty), records, reference, strict=True)
    ):
        n, size, count, holes = spec
        delivered = [f"{j * 5}-{j % 3}" for j in range(n + 1, n + size + 1) if j not in holes][
            :count
        ]
        require(
            len(obs) == 4
            and obs[0] == [n or None, size]
            and obs[-1] == delivered
            and all(
                len(pair) == 2 and all(v is None or type(v) is int for v in pair)
                for pair in obs[:3]
            ),
            "invalid counters or delivery order",
        )
        if obs != expected:
            delta.append(i)
    return delta


def cost(record):
    require(
        record.keys() == {"cpu", "wall"}
        and all(type(v) in (float, int) and math.isfinite(v) and v >= 0 for v in record.values()),
        "invalid cost",
    )
    return Counter(record)


def charge(rows):
    result = Counter()
    for row in rows:
        build = cost(row["compile"])
        test = cost(row["test"])
        require(0 <= row["relink_seconds"] <= build["wall"], "relink time")
        result.update(build + test)
        result.update(executions=1, relink=build["wall"], check=test["wall"])
    return result


def check_total(actual, given):
    require(
        actual.keys() == given.keys()
        and all(math.isclose(v, given[k], rel_tol=1e-12) for k, v in actual.items()),
        "incorrect charge",
    )


def check_trace(decision, names, checks, ids):
    """Derive the bit vector from answers. Recount minimum conflicts without Mosaic."""
    trace = decision["trace"]
    rows = {}
    for point in trace:
        m = point["mask"]
        require(m not in rows and ids[m] == point["tree"], "trace binding")
        values = checks[ids[m]]
        require(
            values.keys() == set(names) and all(type(v) is bool for v in values.values()),
            "bad tests",
        )
        rows[m] = sum(1 << i for i, n in enumerate(names) if values[n])
        require(point["passed"] == rows[m], "different public measurement")
    target = (1 << len(names)) - 1
    hits = [m for m in rows if rows[m] == target]
    if hits:
        require(
            hits == [decision["winner"]]
            and decision["tree"] == ids[hits[0]]
            and decision["status"] == "recovered"
            and decision["residual"] is None,
            "wrong nomination",
        )
        return
    require(decision["winner"] is None, "spurious winner")
    best = min(rows, key=lambda m: (-rows[m].bit_count(), m.bit_count(), m))
    res = decision["residual"]
    require(
        res["witness"] == best
        and res["missing"] == [n for n in names if not checks[ids[best]][n]]
        and res["preserve"] == [n for n in names if checks[ids[best]][n]]
        and res["scope"] == ("enumerated" if decision["exhaustive"] else "observed"),
        "wrong witness",
    )
    core = sum(1 << names.index(n) for n in res["incompatible"])
    missed = [k for k in range(1, target + 1) if all(v & k != k for v in rows.values())]
    require(
        res["core_minimum_cardinality"] is True
        and core in missed
        and core.bit_count() == min(k.bit_count() for k in missed)
        and set(res["incompatible"]) == res["drop_witnesses"].keys(),
        "wrong conflict",
    )
    for n, m in res["drop_witnesses"].items():
        rest = core ^ (1 << names.index(n))
        require(rows[m] & rest == rest, "invalid drop witness")


def verify(data):
    p, s = data["primary"], data["secondary"]
    task = data["task"]
    index = {r["tree"]: r for r in data["index"]}
    ids = {r["mask"]: k for k, r in index.items()}
    require(
        len(index) == len(data["index"]) == 9 and set(ids) == set(range(8)) | {None},
        "program roster",
    )
    ref = ids[None]
    programs = set(index) - {ref}
    reconstruction = data["reconstruction"]
    require(
        p["case"] == CASE
        and p["identity"]["inputs"] == read(ROOT / "multilingual.json")["inputs"][CASE]
        and p["worker"]
        == reconstruction["labels"]
        == read(RESULTS / "multilingual.json")["cases"][CASE]
        and p["base"] == ids[0]
        and p["inputs"] == [ids[6], ids[5]] == data["decisions"]["original"]
        and p["worker"]["terminal"] == ids[5]
        and reconstruction["trees"] == {str(i): ids[i] for i in range(8)}
        and {t for t, r in index.items() if r["is_input"]} == set(p["inputs"]),
        "input drift",
    )
    require(
        set(p["searches"]) == METHODS
        and p["public"].keys() == p["gate"].keys() == programs
        and s["records"].keys() == index.keys(),
        "incomplete panel",
    )
    sealed = json.dumps(p["searches"], sort_keys=True, separators=(",", ":")).encode() + b"\n"
    require(
        sha(sealed) == data["seal_sha256"]
        and sha(p) == s["plan"]["primary"]
        and sha(index) == s["plan"]["review"]
        and sha(s) == task["new_scenarios"],
        "receipt mismatch",
    )
    require(list(grid_specs(True)) == s["plan"]["specs"], "scenario order")
    original = p["reference"][0]["grid"]
    extra = s["records"][ref][0]["extra"]
    require(len(original) == 76 and len(extra) == 28, "panel length")
    checks = {}
    accepted = set()
    disagreements = {}
    for tree, item in index.items():
        m = item["mask"]
        label = "reference" if m is None else str(m)
        gate = p["reference"] if tree == ref else p["gate"][tree]
        public = gate[0] if tree == ref else p["public"][tree]
        repeat = s["records"][tree]
        require(len(gate) == len(repeat) == (2 if m in (7, None) else 1), "missing repetition")
        for group, stage in (
            (gate, "reference" if tree == ref else "gate"),
            (repeat, None),
            ([] if tree == ref else [public], "public"),
        ):
            for i, r in enumerate(group):
                require(
                    r["tree"] == tree
                    and r.get("stage") == stage
                    and r["repeat"] == i
                    and r["patch"] == item["patch"]
                    and r["source"] == item["sha"]
                    and len(r["binary"]) == 64,
                    "event identity",
                )
                if stage != "public":
                    require(
                        r["upstream"] is gate[0]["upstream"]
                        and type(r["upstream"]) is bool
                        and r["grid"] == gate[0]["grid"],
                        "unstable primary result",
                    )
                if stage != "gate":
                    require(public["checks"] == r["checks"], "unstable public result")
                if stage is None:
                    require(r["extra"] == repeat[0]["extra"], "unstable extra result")
        checks[tree] = public["checks"]
        diff = compare(gate[0]["grid"], original)
        disagreements[label] = compare(repeat[0]["extra"], extra, True)
        if tree == ref:
            require(all(checks[ref].values()) and gate[0]["upstream"], "reference failed")
            continue
        ok = gate[0]["upstream"] and not diff
        if ok:
            accepted.add(tree)
        failures = [q for q in NAMES if not checks[tree][q]]
        require(
            data["verified"]["candidate"][label]
            == {
                "accepted": ok,
                "disagreements": diff,
                "failed": failures,
                "pass_count": len(NAMES) - len(failures),
                "upstream": gate[0]["upstream"],
            },
            "grade mismatch",
        )
    require(accepted == {ids[7]} and disagreements == s["disagreements"], "different comparison")
    check_total(charge(itertools.chain.from_iterable(s["records"].values())), s["cost"])
    verify_methods(data, ids, checks, accepted)
    return followup(data, ids, checks, extra)


def verify_methods(data, ids, checks, accepted):
    p = data["primary"]
    summary = data["verified"]
    check_total(charge(p["public"].values()), summary["actual_public"])
    check_total(charge(p["reference"]), summary["actual_reference"])
    check_total(charge(itertools.chain.from_iterable(p["gate"].values())), summary["actual_gate"])
    for name, decision in p["searches"].items():
        replay = {k: v for k, v in decision.items() if k not in ("setup", "planning")}
        require(sha(replay) == data["decisions"]["decisions"][name], "changed replay")
        initial = [ids[0], ids[5]] if name == "terminal" else [ids[0], ids[6], ids[5]]
        order = [r["tree"] for r in decision["trace"]]
        require(
            order[: len(initial)] == initial
            and len(set(order)) == len(order)
            and len(order) - len(initial)
            == decision["attempts"]
            <= (0 if name in ("terminal", "select") else 12),
            "invalid search budget",
        )
        check_trace(decision, NAMES, checks, {0: ids[0], 3: ids[5]} if name == "terminal" else ids)
        query = charge(p["public"][t] for t in order)
        chosen = decision["tree"]
        validation = charge(
            [p["gate"][t][0] for t in initial] + (p["gate"][chosen] if chosen else [])
        )
        setup = cost(p["setup"]) + cost(decision["setup"]) + cost(decision["planning"])
        row = summary["methods"][name]
        require(
            row["order"] == [next(i for i in ids if ids[i] == t) for t in order]
            and row["accepted"] is (chosen in accepted)
            and row["status"] == decision["status"]
            and row["mask"] == decision["winner"]
            and row["attempts"] == decision["attempts"]
            and row["first_hit"] == decision["first_hit"],
            "summary mismatch",
        )
        for key, value in (
            ("charge", query),
            ("validation", validation),
            ("import_setup_plan", setup),
        ):
            check_total(value, row[key])
        for field, parts in (("search", [query]), ("through_validation", [query, validation])):
            check_total({k: setup[k] + sum(v[k] for v in parts) for k in setup}, row[field])


def followup(data, ids, checks, extra):
    task = data["task"]
    s = data["secondary"]
    idx = min(
        s["disagreements"]["7"],
        key=lambda i: (
            s["plan"]["specs"][i][1],
            len(s["plan"]["specs"][i][3]),
            s["plan"]["specs"][i][2:],
        ),
    )
    require(
        task["extra"]
        == {
            "index": idx,
            "scenario": s["plan"]["specs"][idx],
            "name": "before-first",
            "expected": extra[idx],
        },
        "wrong counterexample",
    )
    values = {}
    for m, key in ids.items():
        actual = s["records"][key][0]["extra"][idx]
        values[key] = {**checks[key], "before-first": actual == extra[idx]}
        if m in (None, 5, 7):
            record = data["confirmation"]["witness-" + ("reference" if m is None else str(m))]
            require(
                record["fresh"] is True
                and record["tree"] == key
                and record["checked"] == values[key]
                and record["actual"] == actual
                and record["expected"] == extra[idx]
                and record["shrunk"]
                == [[None, 0], [None, None if m == 7 else 1], [None, None if m == 7 else 2]],
                "different reproduction",
            )
    diag = task["diagnosis"]
    check_trace(diag, NAMES + ["before-first"], values, ids)
    require(
        {r["mask"] for r in diag["trace"]} == set(range(8))
        and diag["exhaustive"]
        and diag["status"] == "exhausted"
        and task["witness"] == ids[diag["residual"]["witness"]]
        and task["checks"] == {ids[m]: values[ids[m]] for m in range(8)},
        "wrong task",
    )
    return {m: [q for q, x in values[tree].items() if not x] for m, tree in ids.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--mask", type=int, choices=range(8))
    choice.add_argument("--reference", action="store_true")
    args = parser.parse_args()
    data = read_gz(RECORD)
    missing = verify(data)
    if args.reference or args.mask is not None:
        print("Recorded missing checks", missing[args.mask])
        return int(bool(missing[args.mask]))
    for label, row in data["verified"]["methods"].items():
        print(
            label,
            row["order"],
            row["status"],
            round(row["search"]["wall"], 2),
            round(row["through_validation"]["wall"], 2),
        )
    for m in range(8):
        print(
            m,
            "extra differences",
            len(data["secondary"]["disagreements"][str(m)]),
            "missing",
            missing[m],
        )
    print(data["task"]["diagnosis"]["residual"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
