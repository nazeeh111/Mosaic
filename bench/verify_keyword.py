"""Recount every keyword trial and optionally rebuild the selected patch without Mosaic."""

from __future__ import annotations

import argparse
import itertools
import json
import tempfile
from collections import Counter
from pathlib import Path

from .evidence import ROOT, read, require, sha
from .rebuild_django import rebuild_pool, syntax
from .verify_fresh import PLANS, RESULTS, read_gz, verify_grade, write
from .verify_recovery import apply, export, files, identity, put

CASE = "14725"
ARCHIVE = RESULTS / "keyword.json.gz"
GATE = ("gate", "repeat")
CHALLENGE = ("base", "answer", "answer-repeat", "reference", "reference-repeat")
ORIGIN = "4e529fa995b2d65e8e97fb2d559404a01630694e0f4330805d2b5c7a87416f75"
MODES = ("forward", "forward-reverse", "direct", "direct-reverse")


def pack(folder):
    def load(key):
        return {k: v for k, v in read(folder / (key + ".json")).items() if k != "tail"}

    bundle = {n: load(n) for n in ("sources", "exception", "plan", "sealed", *GATE, *CHALLENGE)}
    for key, row in bundle["sealed"]["trials"].items():
        require(load("public-" + key) == row, "changed observation")
        require(sha((folder / (key + ".patch")).read_bytes()) == row["patch"], "changed patch")
    return bundle


def reconstruct(data, result, out=None):
    """Separate recipe on a pinned donor. Line numbers are one-based in that donor."""
    bases, pools, roster = rebuild_pool(data, [CASE])
    base = bases[CASE]
    (path,) = base
    lines = pools[CASE][ORIGIN][path].splitlines(keepends=True)
    for number, old, new in [
        (882, b"can_create=True", b"edit_only=False"),
        (902, b"= can_create", b"= not edit_only"),
        (1084, b"):", b", edit_only=False):"),
        (1118, b")", b", edit_only=edit_only)"),
    ]:
        require(lines[number - 1].count(old) == 1, "changed donor")
        lines[number - 1] = lines[number - 1].replace(old, new)
    candidate = {path: b"".join(lines)}
    tree = identity(candidate)
    delta = export(base, candidate)
    require(
        tree == result["sealed"]["selected"] and sha(delta) == result["gate"]["patch"],
        "reconstruction",
    )
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        put(root, base)
        apply(root, delta, base)
        require(files(root, base) == candidate, "different Git result")
    if out:
        with out.open("xb") as stream:
            stream.write(delta)
    return {"answer": tree, "syntax": syntax(candidate[path]), "roster": roster[CASE]}


def expected(mode, size, save):
    """Independently derive both return values and actual database effects."""
    mixed = size == "mixed"
    direct = save == "direct"
    before = [[1, 2, "outside", 9]]
    final = before.copy()
    returned = []
    if mixed:
        before += [[2, 1, "revise", 1], [3, 1, "steady", 1], [4, 1, "remove", 1]]
        final += [[2, 1, "revise", 7], [3, 1, "steady", 1]]
        returned.append([2, "revise", 7])
    if mode != "only":
        for pk, (label, number) in enumerate([("incoming", 3), ("another", 4)], 5 if mixed else 2):
            final.append([pk, 1, label, number])
            returned.append([pk if direct else None, label, number])
    return {
        "valid": True,
        "before": before,
        "after_save": final if direct else before,
        **({} if direct else {"after_caller": final}),
        "returned": returned,
        "changed": [["revise", ["count"]]] if mixed else [],
        "deleted": ["remove"] if mixed else [],
    }


def charge(rows, planning=0):
    return {
        "calls": len(rows),
        "seconds": round(sum(r["elapsed"] for r in rows) + planning, 3),
        "checkout": round(sum(r.get("checkout", 0) for r in rows), 3),
        "child_cpu": round(sum(r["cpu"] for r in rows), 3),
    }


def verify(bundle):
    history = read_gz(RESULTS / "fresh-search.json.gz")[CASE]
    grades = read_gz(RESULTS / "fresh-grades.json.gz")[CASE]
    public = history["public"]
    diagnostic = bundle["exception"]
    plan, seal, sources = (bundle[k] for k in ("plan", "sealed", "sources"))
    require(
        set(sources)
        == {
            "binding",
            "keyword_study",
            "fixtures/creation",
            "observe_binding",
            "fresh_checks",
            "fresh_search",
            "fresh_gate",
        },
        "script set",
    )
    for script, key in sources.items():
        require(sha((ROOT / (script + ".py")).read_bytes()) == key, "driver changed")
    require(sha(sources) == plan["source"] and plan["planning"] >= 0, "planning")
    require(sha(public) == plan["pool"] and sha(plan) == seal["plan"], "changed plan")
    require(
        sha(diagnostic) == plan["diagnostic"]
        and diagnostic["tree"] == public["base"]
        and diagnostic["checks"] == public["measurements"][public["base"]]["checks"],
        "different diagnostic",
    )
    require(
        diagnostic["unbound"]
        == [["inlineformset_factory", "edit_only"], ["modelformset_factory", "edit_only"]],
        "unobserved keyword",
    )
    choices, trials = plan["options"], seal["trials"]
    require(
        len(choices) == len({c["origin"] for c in choices}) == 4 and choices[0]["origin"] == ORIGIN,
        "sources",
    )
    require(
        choices
        == sorted(choices, key=lambda c: (c["rank"], c["origin"], c["provider"], c["caller"])),
        "rank",
    )
    for c in choices:
        require(c["origin"] in public["inputs"] and set(c["variants"]) == set(MODES), "eligibility")
        require(
            all(
                [c[role], c["requested"]] in diagnostic["unbound"]
                for role in ("provider", "caller")
            ),
            "binding",
        )
    require(
        len(trials) == 16 and {k for c in choices for k in c["variants"].values()} == trials.keys(),
        "incomplete trials",
    )
    for key, item in trials.items():
        checks = item["checks"]
        require(
            key == item["tree"]
            and not item.get("error")
            and sorted(checks) == public["names"]
            and all(type(v) is bool for v in checks.values()),
            "public result",
        )
    order = [choices[0]["variants"][n] for n in MODES[:2]]
    wins = [key for key, row in trials.items() if all(row["checks"].values())]
    selected = seal["selected"]
    require(seal["trace"] == order and wins == [selected] == [order[-1]], "nomination")
    require(selected not in public["measurements"], "already searched")
    controls = [grades["negative"], *(grades[k] for k in public["inputs"])]
    require(
        all(
            row["tree"] == key and verify_grade(row, PLANS[CASE]) is False
            for key, row in zip([public["base"], *public["inputs"]], controls, strict=True)
        ),
        "failed pool",
    )
    require(verify_grade(grades["positive"], PLANS[CASE]) is True, "upstream")

    def same(row, source):
        return all(row[k] == source[k] for k in ("patch", "tree"))

    for name in GATE:
        row = bundle[name]
        require(
            same(row, trials[selected])
            and not row["skipped"]
            and verify_grade(row, PLANS[CASE]) is True,
            "grade",
        )
    for name in CHALLENGE:
        row = bundle[name]
        control = (
            grades["negative"]
            if name == "base"
            else grades["positive"]
            if name.startswith("reference")
            else trials[selected]
        )
        require(
            same(row, control)
            and row["driver"] == sources["fixtures/creation"]
            and not row.get("error"),
            "challenge identity",
        )
        for parts in itertools.product(
            ("inline", "model"),
            ("default", "off", "only"),
            ("mixed", "new"),
            ("deferred", "direct"),
        ):
            _, mode, size, save = parts
            want = (
                {"exception": "TypeError"}
                if name == "base" and mode != "default"
                else expected(mode, size, save)
            )
            require(row["-".join(parts)] == want, "SQLite observation")
    new = [diagnostic, *trials.values(), *(bundle[n] for n in (*GATE, *CHALLENGE))]
    require(
        all(
            r["elapsed"] >= r["seconds"] >= 0 and r["cpu"] >= 0 and r.get("checkout", 0) >= 0
            for r in new
        ),
        "cost",
    )
    audit = bundle["archive"]
    roster = audit["roster"]
    require(
        audit["answer"] == selected
        and audit["syntax"]
        and roster.keys() == history["identity"]["pool"].keys(),
        "archive",
    )
    for name, entry in roster.items():
        pin = history["identity"]["pool"][name]
        require(
            entry["eligible"] == ("tree" in pin)
            and ((entry["status"] == "applied") == ("tree" in entry)),
            "applicability",
        )
        if entry["eligible"]:
            require(
                entry["tree"] == pin["tree"] and not entry["reported_success"], "eligible archive"
            )
    return {
        "selected": selected,
        "archive": dict(Counter(r["status"] for r in roster.values())),
        "identical": [n for n, r in roster.items() if r.get("tree") == selected],
        "same_ast": [n for n, r in roster.items() if r.get("syntax") == audit["syntax"]],
        "rank_in_input_order": sorted(
            (c["origin"] for c in choices), key=public["inputs"].index
        ).index(ORIGIN)
        + 1,
        "rank_by_id": sorted(c["origin"] for c in choices).index(ORIGIN) + 1,
        "primary": charge([diagnostic, *(trials[k] for k in order)], plan["planning"]),
        "diagnostic_only": charge([r for k, r in trials.items() if k not in order]),
        "gate": charge([bundle[n] for n in GATE]),
        "challenge": charge([bundle[n] for n in CHALLENGE]),
        "all_new": charge(new, plan["planning"]),
        "historical_controls": charge([*controls, grades["positive"]]),
        "historical_inputs": charge([public["measurements"][k] for k in public["inputs"]]),
        "comparable_syntax": sum(bool(row.get("syntax")) for row in roster.values()),
        "reported_successes": sum(row["reported_success"] for row in roster.values()),
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, help="rebuild the donor pool from pinned archives")
    p.add_argument("--pack", type=Path, help="collect raw measurements")
    p.add_argument("--record", type=Path, default=ARCHIVE)
    p.add_argument("--export", type=Path)
    args = p.parse_args()
    if (args.pack or args.export) and not args.data:
        p.error("reconstruction requires --data")
    bundle = pack(args.pack) if args.pack else read_gz(args.record)
    if args.data:
        result = reconstruct(args.data, bundle, args.export)
        if args.pack:
            bundle["archive"] = result
        require(result == bundle["archive"], "roster mismatch")
    summary = verify(bundle)
    if args.pack:
        write(args.record, bundle)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
