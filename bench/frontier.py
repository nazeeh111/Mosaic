"""Post hoc price/success frontier on exactly the corrected routing cohort."""

from __future__ import annotations

import itertools
import json

from mosaic.routing import Router

from .route_study import dataset, observe, split
from .sources import DATA


def summarize(rows, order):
    trials = [observe(r, order) for r in rows]
    return {
        "order": order,
        "solved": sum(t["solved"] for t in trials),
        "cost": sum(t["usd"] for t in trials),
        "attempts": sum(len(t["attempts"]) for t in trials),
        "api_calls": sum(t["calls"] for t in trials),
    }


def main():
    rows, *_ = dataset()
    names = sorted(rows[0]["outcomes"])
    all_orders = [
        summarize(rows, order) for n in range(1, 4) for order in itertools.permutations(names, n)
    ]
    frontier = []
    best = -1
    for row in sorted(all_orders, key=lambda r: (r["cost"], -r["solved"], r["order"])):
        if row["solved"] > best:
            frontier.append(row)
            best = row["solved"]
    reference = json.loads((DATA / "routing-clean.json").read_text())
    comparisons = {}
    for price, report in reference["plans"].items():
        limit = report["stats"]["fixed"]["cost"]
        hindsight = max(r["solved"] for r in all_orders if r["cost"] <= limit + 1e-7)
        unconstrained = []
        for fold in range(5):
            train = [r for r in rows if split(r["task"]) != fold]
            test = [r for r in rows if split(r["task"]) == fold]
            order = Router(train).advise(names, loss_usd=float(price), horizon=3)["order"]
            unconstrained.append(summarize(test, order))
        comparisons[price] = {
            "best_at_same_cost": hindsight,
            "without_prescribed_first_agent": unconstrained,
        }
        print(
            price,
            hindsight,
            sum(r["solved"] for r in unconstrained),
            sum(r["cost"] for r in unconstrained),
            flush=True,
        )
    result = {
        "singles": all_orders[: len(names)],
        "frontier": frontier,
        "sequences": len(all_orders),
        "comparisons": comparisons,
    }
    (DATA / "frontier.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
