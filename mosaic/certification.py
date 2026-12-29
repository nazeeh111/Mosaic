"""Private, single-use checkpoints for interrupted independent certification."""

from __future__ import annotations

import json
import math
import re
from contextlib import contextmanager
from pathlib import Path

from .experience import _writer
from .workspace import canonical, digest


def _key(name):
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", name):
        raise ValueError("expected a short local checkpoint name")
    return "certify:" + name


def _decode(value):
    try:
        data = json.loads(value)
        if canonical(data) == value:
            return data
    except (TypeError, ValueError, OverflowError, RecursionError):
        pass
    raise ValueError("invalid certification checkpoint data")


def _operation(item):
    return (
        isinstance(item, dict)
        and set(item) == {"role", "tree"}
        and item["role"] in ("base", "input", "confirmation")
        and isinstance(item["tree"], str)
    )


def _read(ledger, name):
    # A single query observes either side of a result commit, even when
    # inspect runs concurrently with the gate.
    key = _key(name)
    final = "certify-receipt:" + name
    rows = dict(
        ledger.db.execute(
            "SELECT key,value FROM meta WHERE key IN (?, ?) OR key GLOB ?", (key, final, key + ":*")
        )
    )
    if not rows:
        return None, [], None
    header = _decode(rows.pop(key, ""))
    if not isinstance(header, list) or len(header) != 2 or not isinstance(header[0], dict):
        raise ValueError("invalid certification checkpoint header")
    head, checksum = header
    if (
        digest(head) != checksum
        or set(head) != {"identity", "count", "last", "closed", "pending", "interrupted"}
        or type(head["count"]) is not int
        or not isinstance(head["interrupted"], list)
        or not all(map(_operation, head["interrupted"]))
        or head["pending"] is not None
        and not _operation(head["pending"])
    ):
        raise ValueError("damaged certification checkpoint")
    receipt = None
    if head["closed"] is not False:
        receipt = _decode(rows.pop(final, ""))
        if (
            not isinstance(receipt, dict)
            or digest(receipt) != head["closed"]
            or receipt.get("task") != ledger.ws.key
            or not isinstance(receipt.get("checkpoint"), dict)
            or receipt["checkpoint"].get("name") != name
        ):
            raise ValueError("damaged certification receipt")
    if head["count"] != len(rows):
        raise ValueError("extra or missing checkpoint result")
    records = []
    last = head["identity"]
    for index in range(len(rows)):
        entry = _decode(rows.get(f"{key}:{index}", ""))
        if not isinstance(entry, list) or len(entry) != 3 or not isinstance(entry[1], dict):
            raise ValueError("invalid checkpoint result")
        last = digest([last, entry])
        records.append(entry)
    if last != head["last"]:
        raise ValueError("damaged checkpoint history")
    return head, records, receipt


def inspect_certification(ledger, name):
    """Look up private progress or a recorded receipt without running checks."""
    head, _, receipt = _read(ledger, name)
    if head is None:
        raise ValueError("unknown certification checkpoint")
    if receipt is not None:
        return {"status": "recorded", "receipt_digest": head["closed"], "receipt": receipt}
    return {
        "status": "unfinished",
        "name": name,
        "completed_evaluations": head["count"],
        "pending": head["pending"],
        "interrupted": head["interrupted"],
    }


@contextmanager
def checkpoint_run(ledger, checkpoint, resume):
    if checkpoint is None and resume is None:
        yield None
        return
    name = checkpoint if resume is None else resume
    if checkpoint is not None and resume is not None:
        raise ValueError("choose either --checkpoint or --resume")
    # The OS releases this lock on process death. No SQLite transaction
    # stays open while a gate runs. Ordinary certifications never take it.
    with _writer(ledger.state):
        yield _Run(ledger, name, resume is not None)


class _Run:
    def __init__(self, ledger, name, resuming):
        self.ledger = ledger
        self.db = ledger.db
        self.name = name
        self.key = _key(name)
        self.resuming = resuming
        self.reused = {}
        self.previous = []
        self.seconds = self.commands = 0
        self.old_seconds = self.old_commands = 0

    def open(self, gate, fingerprint, report, repeat, refine_to, originals):
        # The report commits to the complete snapshot sequence, public
        # contract, implementation and patch. Bind the independent gate too.
        identity = digest(
            [
                "certify-v1",
                self.name,
                str(self.ledger.state),
                digest(report),
                fingerprint,
                repeat,
                str(Path(refine_to).resolve()) if refine_to is not None else None,
            ]
        )
        head, records, receipt = _read(self.ledger, self.name)
        if not self.resuming:
            if head is not None:
                raise ValueError(
                    "checkpoint already used, choose a new name or resume an interruption"
                )
            self.head = {
                "identity": identity,
                "count": 0,
                "last": identity,
                "pending": None,
                "interrupted": [],
                "closed": False,
            }
            with self.db:
                self._save()
            return
        if head is None:
            raise ValueError("unknown certification checkpoint")
        if head["identity"] != identity:
            raise ValueError("certification inputs changed")
        if receipt is not None:
            raise ValueError(
                "certification checkpoint already finished, use inspect --certification"
            )
        self.head = head
        allowed = {
            "input": originals,
            "base": {digest(gate.base)},
            "confirmation": {report["tree"]},
        }
        names, size = set(gate.names), len(gate.commands())
        for role, result, commands in records:
            oid = result["tree"]
            checks = result["checks"]
            seconds = result["seconds"]
            complete = result["error"] is None
            if not (
                oid in allowed.get(role, ())
                and type(seconds) in (float, int)
                and math.isfinite(seconds)
                and seconds >= 0
                and type(commands) is int
                and 0 < commands <= size
                and isinstance(checks, dict)
                and checks.keys() <= names
                and all(type(value) is bool for value in checks.values())
                and (not complete or (commands == size and checks.keys() == names))
                and result["passed"] is (all(checks.values()) if complete else None)
            ):
                raise ValueError("invalid checkpoint result")
            if role == "input" and complete:
                if oid in self.reused:
                    raise ValueError("invalid checkpoint input")
                self.reused[oid] = result
            else:
                self.previous.append({"role": role, **result})
            self.commands += commands
            self.seconds += seconds
        if head["pending"]:
            head["interrupted"].append(head["pending"])
        self.old_commands, self.old_seconds = self.commands, self.seconds

    def _save(self):
        self.db.execute(
            "INSERT OR REPLACE INTO meta VALUES (?,?)",
            (self.key, canonical([self.head, digest(self.head)])),
        )

    def begin(self, role, oid):
        self.head["pending"] = {"role": role, "tree": oid}
        with self.db:
            self._save()

    def record(self, role, result, commands):
        entry = [role, result, commands]
        with self.db:
            self.db.execute(
                "INSERT INTO meta VALUES (?,?)",
                (f"{self.key}:{self.head['count']}", canonical(entry)),
            )
            self.head["count"] += 1
            self.head["last"] = digest([self.head["last"], entry])
            self.head["pending"] = None
            self._save()
        self.commands += commands
        self.seconds += result["seconds"]

    def finish(self, receipt):
        receipt["checkpoint"] = {
            "name": self.name,
            "resumed": self.resuming,
            "reused_inputs": sorted(self.reused),
            "previous": self.previous,
            "interrupted": self.head["interrupted"],
            "completed_test_processes": self.commands,
            "completed_test_seconds": self.seconds,
            "current_test_processes": self.commands - self.old_commands,
            "current_test_seconds": self.seconds - self.old_seconds,
        }
        self.head["closed"] = digest(receipt)
        with self.db:
            # A lost stdout pipe must not erase the completed grade.
            self.db.execute(
                "INSERT INTO meta VALUES (?,?)",
                ("certify-receipt:" + self.name, canonical(receipt)),
            )
            self._save()
