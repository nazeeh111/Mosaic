"""Cost-aware scheduling of approved agents. No provider dependencies.

A plan is contingent on failure. At the same instant, all future failures
in a fixed sequence are hypothetical. When one really happens we can use
its observed expense and solve the decision again.
"""

from __future__ import annotations

import json
import math
from dataclasses import asdict
from functools import cache
from pathlib import Path

from .portfolio import Trial, money, plan


def read_history(path):
    return Router(json.loads(line) for line in Path(path).read_text().splitlines() if line.strip())


class Router:
    """Estimate the joint distribution from overlapping execution histories."""

    def __init__(self, episodes):
        self.history = []
        self.tasks = set()
        self.independent = []
        for row in episodes:
            key = row["task"]
            if not isinstance(key, str) or not key or key in self.tasks:
                raise ValueError("missing or duplicate history task")
            self.tasks.add(key)
            results = {}
            panel = {}
            for name, entry in row["outcomes"].items():
                if not name or type(entry["passed"]) is not bool:
                    raise ValueError("expected a named agent and boolean verdict")
                results[name] = (entry["passed"], money(entry["usd"]))
                if "trials" in entry:
                    trials = [Trial(t["passed"], t["usd"], t["seconds"]) for t in entry["trials"]]
                    if not trials or (trials[0].passed, trials[0].usd) != results[name]:
                        raise ValueError("inconsistent first attempt")
                    panel[name] = trials
            self.history.append((row.get("family"), results))
            if panel:
                self.independent.append(panel)
        if not self.history:
            raise ValueError("empty routing history")

    def pair(
        self,
        agents,
        *,
        strategy,
        loss_usd=2.0,
        second_usd=0.0,
        limits=None,
        reserves=None,
        remaining=None,
        task=None,
    ):
        """Fresh-base attempts only. Pick at most one follow-up, including a retry."""
        if strategy not in {"fixed", "duration"}:
            raise ValueError("unknown two-attempt policy")
        if task in self.tasks:
            raise ValueError("routing history contains this task")
        names = set(agents)
        panel = [row for row in self.independent if names <= row.keys()]
        choice = plan(
            panel,
            names,
            loss_usd=loss_usd,
            second_usd=second_usd,
            limits=limits,
            reserve=reserves,
            remaining=remaining,
        )[strategy]
        return {
            "strategy": strategy,
            "support": len(panel),
            "next": choice.first,
            "policy": asdict(choice),
        }

    def advise(
        self,
        agents,
        *,
        failed=None,
        family=None,
        loss_usd=2.0,
        horizon=2,
        reserves=None,
        remaining=None,
        task=None,
    ):
        """Choose from distinct allowed agents, or stop. All costs are per attempt.

        Only use rows that observed all compared arms and failed the same
        prior arms. Missing measurements must not appear as negative labels.
        """
        if task in self.tasks:
            raise ValueError("routing history contains this task")
        failed = failed or {}
        names = sorted(set(agents) - set(failed))
        if type(horizon) is not int or not 1 <= horizon <= 3 or len(names) > 20:
            raise ValueError("expected 1-3 future attempts and at most 20 agents")
        loss = money(loss_usd)
        if remaining is None:
            remaining = math.inf
        else:
            remaining = money(remaining)
        prices = {n: money(reserves[n]) if reserves is not None else 0 for n in names}
        for v in failed.values():
            if v is not None:
                money(v)
        required = set(names) | set(failed)
        cohort = [
            (group, results)
            for group, results in self.history
            if required <= results.keys() and all(not results[k][0] for k in failed)
        ]
        if not cohort or not names:
            return {
                "next": None,
                "order": [],
                "support": len(cohort),
                "reason": "no_common_history" if not cohort else "no_remaining_agents",
            }

        local = sum(group == family for group, _ in cohort) if family else 0
        population = []
        for group, row in cohort:
            weight = 1.0 + len(cohort) / (local + 20) if family and group == family else 1.0
            for name, spent in failed.items():
                if spent is not None:
                    cost = row[name][1]
                    if cost != spent:
                        weight *= max(0.05, min(cost, spent) / max(cost, spent))
            population.append((weight, row))
        mass = sum(w for w, _ in population)

        @cache
        def solve(used):
            if len(used) >= horizon:
                return 0.0, 0.0, ()
            active = [(w, row) for w, row in population if all(not row[n][0] for n in used)]
            best = (0.0, 0.0, ())
            available = remaining - sum(prices[n] for n in used)
            for name in names:
                if name in used or prices[name] > available + 1e-9:
                    continue
                # A reached step is charged even if it fails. Child mass
                # already accounts for the probability of reaching it.
                pay = success = 0.0
                for weight, row in active:
                    passed, cost = row[name]
                    pay += weight * cost
                    if passed:
                        success += weight
                future, extra, order = solve(tuple(sorted((*used, name))))
                gain = loss * success - pay + future
                if gain > best[0] + 1e-12:
                    best = (gain, pay + extra, (name, *order))
            return best

        gain, pay, order = solve(())
        return {
            "next": order[0] if order else None,
            "order": list(order),
            "reason": "expected_gain" if order else "stop",
            "support": len(cohort),
            "local_support": local,
            "forecast_cost_usd": pay / mass,
            "forecast_success": (gain + pay) / (loss * mass) if loss else 0.0,
        }
