"""Seal the source and query order of each public SymPy comparison before grading."""

from __future__ import annotations

import argparse
import ast
import json
import re
from pathlib import Path

from mosaic.audit import validated
from mosaic.engine import solve
from mosaic.ledger import Ledger

from .capture_excerpt import HERE, NAMES, PATH, SOURCE, TRACE
from .evidence import read, require, sha
from .fragment_screen import elapsed, now
from .sources import DATA

FILE = HERE / "results/excerpt-public.json"
METHODS = (
    "select",
    "adaptive",
    "paired",
    "additive",
    "greedy",
    "whole",
    "consensus",
    "evolve",
    "random",
)


def independent():
    # Read two literal changes as data. No shell or interpreter processes an action.
    path = DATA / "new/19495.traj.json"
    require(sha(path.read_bytes()) == TRACE, "wrong trajectory")
    messages = read(path)["messages"]
    changes = []
    for i in (50, 60):
        (action,) = messages[i]["extra"]["actions"]
        result = messages[i + 1]
        require(
            action["tool_call_id"] == result["tool_call_id"]
            and result["extra"]["returncode"] == 0
            and result["extra"]["raw_output"] == "Replacement succeeded!\n",
            "unconfirmed replacement",
        )
        triples = re.findall(
            r"^(?:target|replacement) = '''(.*?)'''$", action["command"], re.MULTILINE | re.DOTALL
        )
        require(
            len(triples) == 2 and all("\\" not in t and "$" not in t for t in triples), "nonliteral"
        )
        changes.append(triples)
    return changes, messages[53]["extra"]["raw_output"]


def verify_bytes(base, terminal):
    (first, last), output = independent()
    require(
        sha(base.encode()) == SOURCE and first[1] == last[0] and base.count(first[0]) == 1,
        "different original",
    )
    intermediate = base.replace(*first)
    require(
        intermediate.count(last[0]) == 1 and intermediate.replace(*last) == terminal,
        "wrong submission",
    )
    require("".join(intermediate.splitlines(True)[240:248]) == output, "mismatched excerpt")
    return intermediate


def deletion(text):
    # An informed alternative uses only the terminal version and the target branch.
    lines = text.splitlines(True)
    (guard,) = [
        x
        for x in ast.walk(ast.parse(text))
        if isinstance(x, ast.If) and ast.unparse(x.test) == "cond is S.true"
    ]
    del lines[guard.lineno - 1 : guard.end_lineno]
    return "".join(lines)


def compare(folder, kind):
    root = folder / kind
    cli = {k: read(root / (k + ".json")) for k in ["init", "capture", "recover", "audit"]}
    if (root / "reproduce.json").exists():
        cli["reproduce"] = read(root / "reproduce.json")
    path = Path(cli["recover"]["data"]["directory"]) / "report.json"
    with Ledger(root / "state") as ledger:
        audit, report, space, _ = validated(ledger, path)
        require(
            audit["decision_replay"]
            and cli["audit"]["data"]["id"] == audit["id"]
            and (not report["residual"] or not ledger.disputed(report))
            and not any(
                ledger.contradiction(r["tree"], report["fingerprint"], r["passed"])
                for r in report["trace"]
            ),
            "audit",
        )
        base = space.base[PATH]
        terminal = space.render(1)[PATH]
        earlier = verify_bytes(base, terminal)
        expected = sha({PATH: earlier})
        if kind == "excerpt":
            require(
                space.render(2)[PATH] == earlier
                and report["excerpt_match"]
                and not report["new_over_failed_pool"],
                "inferred tree attribution",
            )
        rows = {}
        for e in report["trace"]:
            raw = ledger.evidence(e["tree"], report["fingerprint"], e)
            require(
                not raw["error"] and not raw["unknown"] and not e["cached"],
                "incomplete observation",
            )
            rows[e["tree"]] = {
                "mask": e["mask"],
                "passed": raw["passed"],
                "seconds": raw["elapsed"],
            }

        def measure(tree, role):
            return {"passed": rows[sha(tree)]["passed"]}

        plans = {}
        for method in METHODS:
            start = now()
            ans = solve(
                space,
                NAMES,
                measure,
                seed=378,
                budget=0 if method == "select" else 8,
                method="adaptive" if method == "select" else method,
            )
            timing = elapsed(start)
            chosen = ans["winner"]
            plans[method] = {
                "trees": [t["tree"] for t in ans["trace"]],
                "answer": sha(space.render(chosen)) if chosen is not None else None,
                "status": ans["status"],
                "plan": timing,
            }
        if kind == "plain":
            start = now()
            trimmed = sha({PATH: deletion(terminal)})
            plans["informed_deletion"] = {
                "trees": [*plans["select"]["trees"], trimmed],
                "answer": trimmed if trimmed == expected else None,
                "plan": elapsed(start),
            }
        require(
            plans["adaptive"]["trees"] == [e["tree"] for e in report["trace"]],
            "different CLI choice",
        )
        require(
            all(
                r["passed"] == report["trace"][-1]["passed"] and not r["cached"]
                for r in report["confirmations"]
            ),
            "drifting repeat",
        )
        return {
            "report": sha(report),
            "base": sha(space.base),
            "submission": sha({PATH: terminal}),
            "projection": expected,
            "trials": rows,
            "plans": plans,
            "cost": report["cost"],
            "commands": {k: v["cost"] for k, v in cli.items()},
            "repeat": [r["duration"] for r in report["confirmations"]],
        }


def verify(data):
    first = data["plain"]
    second = data["excerpt"]
    for key in ["base", "submission", "projection"]:
        require(first[key] == second[key], "changed program")
    base, terminal, other = first["base"], first["submission"], first["projection"]
    for kind in ("plain", "excerpt"):
        group = data[kind]
        rows = group["trials"]
        require(
            {t: r["passed"] for t, r in rows.items()}
            == {base: 10, terminal: 11, **({other: 15} if kind == "excerpt" else {})},
            "wrong verdict",
        )
        require(
            set(group["plans"])
            == set(METHODS) | ({"informed_deletion"} if kind == "plain" else set()),
            "missing method",
        )
        require(
            group["cost"]["recovery_model_calls"] == 0
            and group["cost"]["total_agent_usd"] is None
            and group["cost"]["test_processes"] == len(rows) + 2
            and len(group["repeat"]) == 2,
            "wrong charge",
        )
        for method, entry in group["plans"].items():
            order = entry["trees"]
            require(
                order in ([base, terminal], [base, terminal, other]), "unpriced or duplicate input"
            )
            require(
                (len(order) == 3) == (entry["answer"] == other)
                and entry["answer"] in (None, other),
                "unrelated program",
            )
            if method == "informed_deletion":
                require(order[-1] == other, "deletion differs from measured projection")
            else:
                require(
                    set(order) <= rows.keys() and (method != "select" or len(order) == 2),
                    "no evidence",
                )
            times = [
                rows[t]["seconds"] if t in rows else second["trials"][t]["seconds"] for t in order
            ]
            print(
                kind,
                method,
                "public pass" if entry["answer"] else "miss",
                len(order),
                round(sum(times), 3),
            )
        print(
            kind,
            "installed command costs",
            sum(t["wall"] for t in group["commands"].values()),
            "cpu",
            sum(t["cpu"] for t in group["commands"].values()),
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", type=Path)
    parser.add_argument("--file", type=Path, default=FILE)
    args = parser.parse_args()
    data = (
        read(args.file)
        if not args.pack
        else {key: compare(args.pack, key) for key in ("plain", "excerpt")}
    )
    verify(data)
    if args.pack:
        with args.file.open("x") as dst:
            print(json.dumps(data, sort_keys=True, indent=2, allow_nan=False), file=dst)
