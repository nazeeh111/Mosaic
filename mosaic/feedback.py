"""A worker asks a question. Only the supervisor runs the pinned contract."""

from __future__ import annotations

import json
import os
import re
import sqlite3
import subprocess
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .edits import bits
from .workspace import canonical, digest, read_tree

TRIALS = 4
MAX_PATCH = 256_000


def limit(value):
    if type(value) is not int or not 0 <= value <= 16:
        raise ValueError("feedback must be an integer from 0 to 16")
    return value


def expectations(expect, names):
    if (
        not isinstance(expect, dict)
        or not expect.keys() <= set(names)
        or not all(type(v) is bool for v in expect.values())
    ):
        raise ValueError("predictions must map known check names to true or false")
    return expect


def parse_predictions(value):
    from .execution import _unique

    result = json.loads(value, object_pairs_hook=_unique)
    if not isinstance(result, dict):
        raise TypeError("predictions must be an object")
    return result


def accounting(runs):
    """Pin only completed worker experiments visible when this report was made."""
    items = {r["run"]: r["outcome"]["feedback"] for r in runs if "feedback" in (r["outcome"] or {})}
    if not items:
        return {}
    return {
        "worker_test_receipts": {run: digest(v) for run, v in items.items()},
        "worker_test_processes": sum(v["test_processes"] for v in items.values()),
        "worker_test_wall_seconds": sum(v["test_wall_seconds"] for v in items.values()),
        "worker_test_cost_complete": all(v.get("cost_complete", False) for v in items.values()),
    }


def probe(label, expect=None):
    """Client side. The only shared files are in the worker checkout."""
    from .execution import checkpoint

    if not (os.environ.get("MOSAIC_TASK") and os.environ.get("MOSAIC_ROOT")):
        raise ValueError("probe must run inside a worker with --feedback")
    task = json.loads(os.environ["MOSAIC_TASK"])
    settings = task.get("feedback")
    if not settings:
        raise ValueError("this worker has no feedback budget")
    root = Path(os.environ["MOSAIC_ROOT"])
    spec = expectations({} if expect is None else expect, task["checks"])
    token = uuid.uuid4().hex
    events = root / ".mosaic/events"
    original = events.stat()
    item = checkpoint(label, request={"id": token, "expect": spec})
    answer = events / (token + ".reply")
    stop = time.monotonic() + settings["timeout"]
    while not answer.exists():
        if time.monotonic() >= stop:
            raise ValueError("feedback did not arrive before the worker deadline")
        time.sleep(0.05)
    if (
        answer.is_symlink()
        or events.is_symlink()
        or events.parent.is_symlink()
        or not os.path.samestat(original, events.stat())
    ):
        raise ValueError("worker feedback directory changed")
    result = json.loads(answer.read_bytes())
    if result["tree"] != item["tree"]:
        raise ValueError("feedback refers to different files")
    if digest(read_tree(root, task["paths"])) != item["tree"]:
        result.pop("patch", None)
        result["workspace_changed"] = True
    return result


def _comparisons(report, space):
    """Report actual pairs one recorded edit apart, never hypothetical effects."""
    rows = {
        r["mask"]: r
        for r in report["trace"]
        if r["passed"] is not None and not r.get("unknown") and space.valid(r["mask"])
    }
    names = report["names"]
    changes = []
    for m, after in rows.items():
        for b in bits(m):
            before = rows.get(m ^ b)
            if not before or before["passed"] == after["passed"]:
                continue
            diff = before["passed"] ^ after["passed"]
            edit = space.items[b]
            changes.append(
                {
                    "path": edit.path,
                    "line": (space.base[edit.path] or "").count("\n", 0, edit.start) + 1,
                    "without": before["tree"],
                    "with": after["tree"],
                    "gains": [names[t.bit_length() - 1] for t in bits(diff & after["passed"])][:12],
                    "losses": [names[t.bit_length() - 1] for t in bits(diff & before["passed"])][
                        :12
                    ],
                }
            )
            if len(changes) == 4:
                return changes
    return changes


def _revealed(report, space):
    """A newly visited region is a lead. Its lines belong to the pinned base."""
    result = []
    for row in report["trace"]:
        for mask, test, group in row["decision"].get("revealed", []):
            edit = space.items[group & -group]
            result.append(
                {
                    "tree": digest(space.render(mask)),
                    "check": report["names"][test.bit_length() - 1],
                    "path": edit.path,
                    "base_edit_line": (space.base[edit.path] or "").count("\n", 0, edit.start) + 1,
                }
            )
            if len(result) == 4:
                return result
    return result


def experiment(state, tree, *, coverage=False, objective=None):
    """Use the same audited recovery process as a completed run, on a restricted panel."""
    from .audit import validated
    from .engine import recover
    from .ledger import Ledger

    with Ledger(state) as log:
        report, out = recover(
            log,
            budget=TRIALS,
            method="intervene",
            reuse=True,
            reduce=False,
            probe_tree=tree,
            coverage=coverage,
        )
        _, _, space, _ = validated(log, out / "report.json")
        names = report["names"]
        rows = {r["tree"]: r for r in report["trace"]}
        current = rows.get(tree)
        reply = {
            "tree": tree,
            "report": out.name,
            "status": report["status"],
            "attempts": report["attempts"],
            "test_processes": report["cost"]["test_processes"],
            "test_wall_seconds": report["cost"]["test_wall_seconds"],
            "unmeasured_history": report["cost"]["unmeasured_history"],
        }
        if coverage:
            reply["profiles"] = report["cost"]["profiles"]
            reply["profile_errors"] = report["cost"]["profile_errors"]
            reply["new_regions"] = _revealed(report, space)
        if (report.get("residual") or {}).get("progress"):
            reply["progress"] = report["residual"]["progress"]
        if (
            not current
            or current["passed"] is None
            or current.get("unknown")
            or report["status"] in ("broken_base", "unstable")
        ):
            return reply, None
        score = current["passed"]

        def labels(mask):
            return [names[b.bit_length() - 1] for b in bits(mask)]

        baseline = rows[digest(space.base)]["passed"]
        reply["current"] = {
            "gained": labels(score & ~baseline),
            "lost": labels(baseline & ~score),
            "missing": labels(log.ws.target ^ score),
            "eligible": space.valid(current["mask"]),
        }
        if "source_errors" in current:
            reply["current"]["source_errors"] = current["source_errors"]
        if objective and "focus" in objective:
            from .comparisons import assess

            reply["focus"] = assess(objective, current, reply["current"]["eligible"])
        reply["contrasts"] = _comparisons(report, space)
        patch = None
        if "tree" in report and report["status"] != "inconclusive":
            best = report["tree"]
            passed = rows[best]["passed"]
            reply["best"] = {
                "tree": best,
                "gained": labels(passed & ~score),
                "lost": labels(score & ~passed),
                "missing": labels(log.ws.target ^ passed),
                "confirmed": len(report["confirmations"]),
            }
            if report["residual"]:
                reply["conflict"] = {
                    k: report["residual"][k]
                    for k in ("incompatible", "scope", "core_minimum_cardinality")
                }
            if passed != score and (passed & score) == score:
                old, new = log.tree(tree), log.tree(best)
                raw = log.ws.patch(new, base=old)
                if 0 < len(raw) <= MAX_PATCH and log.ws.apply(raw, base=old) == new:
                    patch = raw
        log.ws.require_fingerprint(report["fingerprint"])
        return reply, patch


class Lab:
    """Serialize tests off the worker polling thread. Bound unique requests per run."""

    def __init__(self, ledger, events, budget, *, coverage=False, objective=None):
        self.objective = objective
        self.ledger = ledger
        self.events = events
        self.start = events.stat()
        self.budget = limit(budget)
        self.coverage = coverage
        self.fingerprint = ledger.ws.fingerprint()
        self.jobs = {}
        self.tokens = set()
        self.pending = []
        self.records = []
        self.pool = ThreadPoolExecutor(max_workers=1)

    def _send(self, token, response, patch=None):
        if (
            not re.fullmatch("[a-f0-9]{32}", token)
            or self.events.is_symlink()
            or self.events.parent.is_symlink()
            or not os.path.samestat(self.start, self.events.stat())
        ):
            raise ValueError("invalid feedback request or worker directory")
        if patch:
            path = self.events / (token + ".patch")
            with path.open("xb") as f:
                f.write(patch)
            response["patch"] = {
                "path": ".mosaic/events/" + path.name,
                "sha256": digest(patch),
                "relative_to": response["tree"],
            }
        part = self.events / (token + ".part")
        with part.open("x") as f:
            f.write(canonical(response))
        part.rename(self.events / (token + ".reply"))

    def request(self, item, tree, *, rejected=False):
        if (
            not isinstance(item, dict)
            or not isinstance(item.get("id"), str)
            or not re.fullmatch("[a-f0-9]{32}", item["id"])
        ):
            return
        token = item["id"]
        if token in self.tokens:
            return
        self.tokens.add(token)
        try:
            predicted = expectations(item.get("expect", {}), self.ledger.ws.names)
        except ValueError:
            status = "invalid_prediction"
        else:
            status = "capture_limit" if rejected else None
            if not status and tree not in self.jobs and len(self.jobs) >= self.budget:
                status = "feedback_limit"
        if status:
            reply = {"tree": tree, "status": status}
            self.records.append({**reply, "reused": False})
            self._send(token, reply)
            return
        duplicate = tree in self.jobs
        if not duplicate:
            self.jobs[tree] = self.pool.submit(
                experiment,
                self.ledger.state,
                tree,
                coverage=self.coverage,
                **({"objective": self.objective} if self.objective else {}),
            )
        self.pending.append((tree, token, predicted, duplicate))

    def deliver(self, *, closing=False):
        if closing:
            self.pool.shutdown(wait=True, cancel_futures=True)
        waiting = []
        for tree, token, predicted, duplicate in self.pending:
            job = self.jobs[tree]
            if not job.done():
                waiting.append((tree, token, predicted, duplicate))
                continue
            record = {"tree": tree, "reused": duplicate}
            patch = None
            if job.cancelled():
                reply = {"tree": tree, "status": "cancelled"}
            else:
                try:
                    reply, patch = job.result()
                    self.ledger.ws.require_fingerprint(self.fingerprint)
                except (
                    OSError,
                    ValueError,
                    RuntimeError,
                    sqlite3.Error,
                    subprocess.TimeoutExpired,
                ):
                    record["cost_incomplete"] = True
                    reply = {"tree": tree, "status": "inconclusive"}
                    patch = None
                reply = {**reply, "reused": duplicate}
            if predicted:
                current = reply.get("current")
                unexpected = [
                    k for k, v in predicted.items() if current and (k in current["missing"]) == v
                ]
                reply["prediction"] = {
                    "expected": predicted,
                    "contradicted": unexpected,
                    "unanswered": [] if current else list(predicted),
                }
            record.update(
                {
                    k: reply[k]
                    for k in (
                        "report",
                        "status",
                        "prediction",
                        "attempts",
                        "profiles",
                        "profile_errors",
                        "test_processes",
                        "test_wall_seconds",
                    )
                    if k in reply
                }
            )
            self.records.append(record)
            if not closing:
                self._send(token, reply, patch)
        self.pending = waiting

    def close(self):
        self.deliver(closing=True)
        unique = [r for r in self.records if not r["reused"]]
        return {
            "limit": self.budget,
            "attempts": sum(r.get("attempts", 0) for r in unique),
            "receipts": self.records,
            "cost_complete": not any(r.get("cost_incomplete") for r in unique),
            "test_processes": sum(r.get("test_processes", 0) for r in unique),
            "test_wall_seconds": sum(r.get("test_wall_seconds", 0.0) for r in unique),
        }
