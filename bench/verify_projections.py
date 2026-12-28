"""Account for follow-ups to the five-case public test. No target programs run here."""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path

from .evidence import ROOT, read, require, sha
from .verify_fresh import PLANS, RESULTS, TASKS, read_gz, verify, verify_grade, write

FILE = RESULTS / "projections.json.gz"
CLI = {"14608": "keyword", "15741": "lift", "15916": "overwrite"}
COUNT = {"14608": 5, "15741": 12, "15916": 5}


def stage(folder):
    """Restore the published decisions only in empty, matching pool directories."""
    studies = read_gz(RESULTS / "fresh-search.json.gz")
    verify(studies, read_gz(RESULTS / "fresh-grades.json.gz"))
    for case, pair in studies.items():
        target = folder / case
        require(read(target / "pool.json") == pair["identity"]["pool"], "wrong inputs")
        require(not (target / "public").exists(), "use a fresh pool directory")
    for case, pair in studies.items():
        target = folder / case / "public"
        target.mkdir()
        with (target / "sealed.json").open("x") as out:
            json.dump(pair["public"], out, sort_keys=True)
        require(read(target / "sealed.json") == pair["public"], "staging mismatch")


def pack(folder, cli, probes, rebuilt):
    def trial(path):
        return {k: v for k, v in read(path).items() if k != "tail"}

    result = {
        "projected": {},
        "cli": {},
        "challenge": {},
        "roster": read(rebuilt),
        "diagnostics": {},
    }
    for c in TASKS:
        # A failed method can report many separate subtest exceptions.
        # Save runner summaries without private tracebacks.
        kinds = {}
        for p in sorted((folder / "gates" / c).glob("*.json")):
            row = read(p)
            if row.get("failed"):
                summary = re.findall(r"^FAILED \(([^)\n]+)\)", row["tail"], re.MULTILINE)
                require(len(summary) == 1, "missing terminal grade")
                kinds[p.stem] = {
                    k: int(v) for k, v in re.findall(r"(errors|failures|skipped)=(\d+)", summary[0])
                }
        if not (folder / "gates").exists():
            # Replaying the follow-up keeps the primary calibration and
            # measurements exactly as registered, including error counts.
            kinds = read_gz(FILE)["diagnostics"][c]
        result["diagnostics"][c] = kinds
        path = folder / "projected" / c
        result["projected"][c] = {
            "study": read(path / "sealed.json"),
            "extra": {
                p.stem: trial(p)
                for label in ("gate", "repeat")
                for p in path.glob(label + "-*.json")
            },
        }
        if c in CLI:
            result["cli"][c] = {
                "search": read(cli / c / "decision.json"),
                "graded": [trial(cli / c / f"check-{n}.json") for n in (1, 2)],
            }
            search = result["cli"][c]["search"]
            live = read(cli / c / "state" / "results" / search["report"][:20] / "report.json")
            require(
                sha(live) == search["report"]
                and (live["tree"], live["patch_sha256"]) == (search["tree"], search["patch"]),
                "wrong local report",
            )
            result["challenge"][c] = {p.stem: read(p) for p in sorted((probes / c).glob("*.json"))}
    return result


def check_cli(c, raw, archive, grade, record, *, replay):
    r = raw["search"]
    require(
        r["case"] == c and r["identity"] == sha(archive) and r["base"] == TASKS[c]["base"],
        "CLI task",
    )
    public = archive["public"]
    controls = [public["base"], *public["inputs"]]
    v = r["decisions"]
    require([row[0] for row in v[:-1]] == controls, "changed controls")
    require(
        [row[1] for row in v[:-1]] == ["base"] + ["input"] * len(public["inputs"]), "wrong roles"
    )
    require(
        all(row[2] == public["measurements"][row[0]]["bits"] for row in v[:-1]),
        "different input outcome",
    )
    target = (1 << len(public["names"])) - 1
    tree = r["tree"]
    require(v[-1][:3] == [tree, "search", target] and v[-1][3]["arm"] == CLI[c], "first attempt")
    require(
        r["status"] == "recovered"
        and r["new"]
        and tree not in controls
        and r["confirmations"] == [target, target],
        "public success",
    )
    require(not any(grade[k]["failed"] == [] for k in public["inputs"]), "passing original")
    key = read(ROOT / "fresh-recipes.json")[c]
    require((key["tree"], key["patch"]) == (tree, r["patch"]), "recipe")
    if not replay:
        require(key["report"] == r["report"], "frozen report")
    pool = archive["identity"]["pool"]
    owners = {pool[name]["tree"] for group in r["donors"].values() for name in group}
    require(owners == {s["donor"] for s in key["instructions"]}, "source attribution")
    require(
        r["cross_run_required"] == (not set.intersection(*map(set, r["donors"].values()))),
        "cross-run claim",
    )
    require(len(raw["graded"]) == 2, "repeat missing")
    for row in raw["graded"]:
        require(row["tree"] == tree and row["patch"] == r["patch"], "different graded answer")
        require(verify_grade(row, PLANS[c]) and not row["skipped"], "independent check")
    cost = r["cost"]
    require(
        cost["test_processes"] == len(v) + 2
        and not cost["recovery_model_calls"]
        and cost["total_agent_usd"] is None,
        "wrong costs",
    )
    require(record["answer"] == tree and record["patch"] == r["patch"], "alternate roster")
    roster = record["archives"]
    require(roster.keys() == pool.keys(), "coverage")
    for name, col in roster.items():
        require(col["eligible"] == ("tree" in pool[name]), "switching pools")
        if col["eligible"]:
            require(col["tree"] == pool[name]["tree"] and col["tree"] != tree, "repeated solution")
    for kind, field, compare in (
        ("identical", "tree", tree),
        ("same_ast", "syntax", record["syntax"]),
    ):
        require(
            record[kind] == sorted(n for n, g in roster.items() if g.get(field) == compare),
            "match counts",
        )


def challenge(c, rows, decision, grade):
    pin = rows["pin"]
    require(
        pin["driver"] == sha((ROOT / "fixtures/django_observe.py").read_bytes())
        and pin["claim"] == sha(decision),
        "challenge pin",
    )
    names = ("base", "answer", "reference", "answer-repeat", "reference-repeat")
    require(set(rows) == {"pin", *names}, "challenge executions")
    outcomes = {}
    for name in names:
        ident = name.removesuffix("-repeat")
        record = rows[name]
        require(
            record["tree"]
            == {
                "base": pin["source"],
                "answer": decision["tree"],
                "reference": grade["positive"]["tree"],
            }[ident],
            "source identity",
        )
        require(
            record["seconds"] >= 0
            and record["elapsed"] >= record["seconds"]
            and record["cpu"] >= 0,
            "unpriced run",
        )
        outcomes[name] = {k: v for k, v in record.items() if isinstance(v, dict)}
        require(
            len(outcomes[name]) == COUNT[c] and outcomes[name].keys() == outcomes["base"].keys(),
            "missing observation",
        )
        if name != ident:
            require(outcomes[name] == outcomes[ident], "unstable outputs")
    require(pin["source"] == grade["negative"]["tree"], "changed negative")
    return {
        key: sum(t != outcomes["reference"][n] for n, t in outcomes[key].items())
        for key in ("base", "answer")
    }


def validate(data, *, replay=False):
    studies = read_gz(RESULTS / "fresh-search.json.gz")
    grades = read_gz(RESULTS / "fresh-grades.json.gz")
    verify(studies, grades)
    summary = {
        "cli": {},
        "challenge": {},
        "arms": {a: Counter() for a in ("guided", "drop", "lift")},
    }
    require(set(data["projected"]) == TASKS.keys() and set(data["cli"]) == set(CLI), "panel")
    for c, item in studies.items():
        public = item["public"]
        gate = grades[c]
        initial = [public["base"], *public["inputs"]]
        reported = data["diagnostics"][c]
        require(set(reported) == {k for k, v in gate.items() if v.get("failed")}, "hidden failure")
        for k, r in reported.items():
            require(
                r.get("failures", 0) + r.get("errors", 0) >= len(gate[k]["failed"]),
                "missing subtests",
            )
        panel = data["projected"][c]
        study = panel["study"]
        plan = study["plan"]
        require(
            plan["source"] == sha(public)
            and plan["version"] == sha((ROOT / "project_edits.py").read_bytes())
            and plan["runner"] == sha((ROOT / "project_study.py").read_bytes()),
            "changed design",
        )
        target = plan["target"]
        require(target == (1 << len(public["names"])) - 1, "target")
        known = public["measurements"]
        selected = next((k for k in public["inputs"] if known[k]["bits"] == target), None)
        require(selected == plan["selected"], "overlooked original")
        records = study["observations"]
        used = set()
        require(study["arms"].keys() == summary["arms"].keys(), "missing arm")
        for arm, d in study["arms"].items():
            steps = plan["arms"][arm]
            trace = d["trace"]
            used.update(trace)
            require(
                len(steps["order"]) <= 4
                and trace == [x["tree"] for x in steps["order"][: len(trace)]],
                "trial cap",
            )
            require(all(set(x["sources"]) <= set(initial) for x in steps["order"]), "provenance")
            require(not set(trace) & set(initial) and len(trace) == len(set(trace)), "duplicate")
            for key in trace:
                row = records[key]
                require(
                    row["tree"] == key and (key not in known or row == known[key]),
                    "wrong measurement",
                )
                require(
                    row["bits"]
                    == sum(1 << i for i, n in enumerate(public["names"]) if row["checks"][n]),
                    "verdict",
                )
            winner = next((k for k in trace if records[k]["bits"] == target), selected)
            require(winner == d["winner"], "incorrect nominee")
            require(
                (winner is None and len(trace) == len(steps["order"]))
                or (winner == selected and selected and not trace)
                or (winner and trace and trace[-1] == winner),
                "stopping rule",
            )
            tests = [known[k] for k in initial] + [records[k] for k in trace]
            gated = [gate["negative"], *[gate[k] for k in public["inputs"]]]
            status = "miss"
            if winner in public["inputs"]:
                require(gate[winner]["failed"], "different original result")
                status = "rejected"
            elif winner:
                outputs = (
                    [gate[winner], gate["repeat-" + winner]]
                    if winner in gate
                    else [panel["extra"][p + "-" + winner] for p in ("gate", "repeat")]
                )
                for output in outputs:
                    require(
                        output["tree"] == winner
                        and output["patch"] == records[winner]["patch"]
                        and verify_grade(output, PLANS[c]),
                        "gate drift",
                    )
                require(all(t["failed"] for t in gated), "input already passed")
                gated.extend(outputs)
                status = "new"
            summary["arms"][arm].update(
                {
                    status: 1,
                    "first": int(status == "new" and len(trace) == 1),
                    "extra": len(trace),
                    "public": len(tests),
                    "gate": len(gated),
                    "search_s": steps["seconds"] + sum(t["elapsed"] for t in tests),
                    "gate_s": sum(t["elapsed"] for t in gated),
                    "child_cpu": sum(t["cpu"] for t in tests + gated),
                }
            )
        require(used == records.keys(), "missing observation")
        winner = study["arms"]["guided"]["winner"]
        if winner and winner != selected:
            source = next(s for s in plan["arms"]["guided"]["order"] if s["tree"] == winner)
            require(
                set(source["sources"]) == study["withdrawals"].keys()
                and all(winner not in r["nominees"] for r in study["withdrawals"].values()),
                "withdrawals",
            )
        if c in CLI:
            x = data["cli"][c]
            record = data["roster"][c]
            check_cli(c, x, item, gate, record, replay=replay)
            r = x["search"]
            summary["cli"][c] = {
                "tests": len(PLANS[c]["names"]),
                "processes": r["cost"]["test_processes"],
                "wall": r["seconds"],
                "setup": r["setup"],
                "audit": r["audit"],
                "independent": sum(t["elapsed"] for t in x["graded"]),
                "matches": len(record["identical"]),
                "syntax": len(record["same_ast"]),
                "applied": sum(t["status"] == "applied" for t in record["archives"].values()),
            }
            summary["challenge"][c] = challenge(c, data["challenge"][c], r, gate)
    return summary


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--stage", type=Path, help="restore the frozen primary decisions in a fresh pool"
    )
    p.add_argument(
        "--replay",
        action="store_true",
        help="use new run IDs while requiring identical program and patch",
    )
    p.add_argument("--pack", type=Path, help="fresh data directory")
    p.add_argument("--cli", type=Path)
    p.add_argument("--challenge", type=Path)
    p.add_argument("--roster", type=Path)
    p.add_argument("--file", type=Path, default=FILE)
    args = p.parse_args()
    if args.stage:
        stage(args.stage)
        return
    if args.pack and not all([args.roster, args.cli, args.challenge]):
        p.error("--pack requires --roster, --cli and --challenge")
    data = (
        pack(args.pack, args.cli, args.challenge, args.roster) if args.pack else read_gz(args.file)
    )
    summary = validate(data, replay=args.replay)
    if args.pack:
        write(args.file, data)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
