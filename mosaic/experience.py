"""Transfer directional preferences between failed tasks without transferring code."""

from __future__ import annotations

import contextlib
import json
import os
import re
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

from .edits import Space, bits
from .workspace import canonical, digest


def signatures(space):
    """Identify reversible, unambiguous changes to one physical line.

    Keep the whole line as context. An unrelated change may shift the
    line. Two identical lines or a second edit on it preclude attribution.
    """
    locations = {}
    original = 0
    for mask in space.originals:
        original |= mask
    lines = {}
    for b in bits(original):
        e = space.items[b]
        if e.file or not (source := space.base[e.path]):
            continue
        if e.path not in lines:
            lines[e.path] = Counter(source.split("\n"))
        start = source.rfind("\n", 0, e.start) + 1
        stop = source.find("\n", e.end)
        if stop == -1:
            stop = len(source)
        before = source[start:stop]
        after = source[start : e.start] + e.text + source[e.end : stop]
        if (
            max(len(before), len(after)) > 4096
            or "\n" in before
            or "\n" in after
            or not before.strip()
            or not after.strip()
            or lines[e.path][before] != 1
            or lines[e.path][after]
        ):
            continue
        key = digest(["line-pair-v1", e.path, *sorted((before, after))])
        locations[b] = (key, 1 if before < after else -1, start, stop)
    for b, (key, direction, start, stop) in locations.items():
        path = space.items[b].path
        others = sum(
            c
            for c in bits(space.paths[path] & original & ~b)
            if space.items[c].start <= stop and space.items[c].end >= start
        )
        yield b, key, direction, others


def _directions(rows, b, blocked):
    """Require a strict gain with no loss. Mixed effects earn no vote."""
    for m, v in rows.items():
        if m & (b | blocked) or m | b not in rows:
            continue
        w = rows[m | b]
        if w & ~v and not v & ~w:
            yield 1, m
        elif v & ~w and not w & ~v:
            yield -1, m


def receipt(space, trace, task, report):
    """One net vote per line pair. Cite a witness inside the sealed trace."""
    positions = {
        r["mask"]: i
        for i, r in enumerate(trace)
        if r["passed"] is not None and not r.get("unknown") and space.valid(r["mask"])
    }
    rows = {m: trace[i]["passed"] for m, i in positions.items()}
    support = defaultdict(dict)
    for b, key, orientation, others in signatures(space):
        for sign, mask in _directions(rows, b, others):
            support[key].setdefault(sign * orientation, [positions[mask], positions[mask | b]])
    votes = {}
    for key, sides in support.items():
        if len(sides) == 1:
            ((direction, pair),) = sides.items()
            votes[key] = [direction, *pair]
    data = {
        "version": 1,
        "source": digest(space.base),
        "task": task,
        "report": report,
        "votes": votes,
    }
    return {**data, "digest": digest(data)}


class KnownSolution(ValueError):
    """The task is already solved in the current evidence environment."""


def distill(ledger, path):
    """Learn only from a current, uncontradicted miss, without running code."""
    from .audit import audit

    info = audit(ledger, path)
    report = ledger.report(info["id"])
    if (
        report["status"] not in {"exhausted", "no_proposal", "budget", "time_limit"}
        or not report["residual"]
    ):
        raise ValueError("distillation requires a stable unresolved search")
    if ledger.observed_success(report["fingerprint"]):
        raise KnownSolution("an admissible solution was already observed for this task")
    origins = [{k: v for k, v in s.items() if k != "mask"} for s in report["snapshots"]]
    if (
        not ledger.current(info["id"], origins)
        or report["fingerprint"] != ledger.ws.fingerprint()
        or ledger.disputed(report)
    ):
        raise ValueError("expected the current report without contrary evidence")
    # Original edits are the prefix of every expanded vocabulary. Exclude
    # synthesized masks and never learn from an unexecuted nomination.
    originals = dict.fromkeys(s["tree"] for s in origins)
    space = Space(
        ledger.ws.base,
        [ledger.tree(oid) for oid in originals],
        ledger.ws.spec.get("requires"),
        expand=False,
    )
    return receipt(space, report["trace"], report["task"], digest(report))


def read(path):
    with Path(path).open("rb") as stream:
        raw = stream.read(4_000_001)
    if len(raw) > 4_000_000:
        raise ValueError("experience exceeds 4 MB")
    return [json.loads(line) for line in raw.splitlines() if line.strip()]


def _counts(records, task=None, current=None):

    def fingerprint(v):
        return isinstance(v, str) and re.fullmatch("[0-9a-f]{64}", v)

    tasks, sources = set(), set()
    counts = defaultdict(lambda: [0, 0])
    if not isinstance(records, list) or not records or len(records) > 4096:
        raise ValueError("expected 1 to 4096 experience records")
    for row in records:
        if (
            not isinstance(row, dict)
            or set(row) != {"version", "task", "report", "source", "votes", "digest"}
            or type(row["version"]) is not int
            or row["version"] != 1
            or not all(fingerprint(row[k]) for k in ("task", "report", "source"))
            or not isinstance(row["votes"], dict)
            or len(row["votes"]) > 1024
            or digest({k: v for k, v in row.items() if k != "digest"}) != row["digest"]
        ):
            raise ValueError("damaged experience receipt")
        if row["task"] == task or row["source"] == current:
            raise ValueError("training task or source reused for evaluation")
        if row["task"] in tasks or row["source"] in sources:
            raise ValueError("repeated training task or source")
        tasks.add(row["task"])
        sources.add(row["source"])
        for key, value in row["votes"].items():
            if (
                not fingerprint(key)
                or not isinstance(value, list)
                or len(value) != 3
                or any(type(n) is not int for n in value)
                or value[0] not in (-1, 1)
                or min(value[1:]) < 0
                or value[1] == value[2]
            ):
                raise ValueError("invalid experience vote")
            counts[key][int(value[0] < 0)] += 1
    return counts


def preferences(space, records, task=None):
    """Rank only current edits. Ties provide no preference."""
    counts = _counts(records, task, digest(space.base))
    result = {}
    for b, key, orientation, _ in signatures(space):
        wins, losses = counts[key]
        if wins != losses:
            result[b] = [wins, losses] if orientation > 0 else [losses, wins]
    return result


def propose(planner, rows, seen, advice):
    """Rank feasible edit combinations. A local counterexample vetoes a prior."""
    space = planner.space
    weights = {}
    for bit, (wins, losses) in advice.items():
        margin = wins - losses
        if not any(sign * margin < 0 for sign, _ in _directions(rows, bit, 0)):
            weights[bit] = round(1_000_000 * margin / (wins + losses))
    if not weights:
        return None
    known = sum(weights)
    plus = sum(b for b, w in weights.items() if w > 0)
    backgrounds = {m & ~known for m in rows}
    if planner.complete:
        pool = (m for m in planner.universe if m & ~known in backgrounds)
    else:
        # Bound work without treating an incomplete search as exhaustion.
        candidates = set()
        order = sorted(bits(plus), key=lambda b: (weights[b], -b))
        for m in sorted(rows, key=lambda m: (-rows[m].bit_count(), m.bit_count(), m))[:16]:
            anchor = m & ~known
            for bit in order:
                anchor = space.overlay(anchor, bit)
            candidates.update([anchor, space.close(anchor)])
            candidates.update(
                space.overlay(anchor & ~bit, bit & ~anchor) for bit in list(bits(known))[:32]
            )
        pool = (m for m in sorted(candidates) if space.valid(m))

    def rank(m):
        score = sum(weights[b] for b in bits(m & known))
        return -score, m.bit_count(), m

    ordered = sorted((m for m in pool if m not in seen), key=rank)
    for m in ordered[:32]:
        if space.parses(m):
            return m, {
                "arm": "experience",
                "preferred": plus,
                "opposed": known ^ plus,
                "score": -rank(m)[0],
            }
    return None


def queries(trace):
    return sum(r["decision"].get("arm") == "experience" and not r["cached"] for r in trace)


@contextlib.contextmanager
def _writer(directory):
    # The lock lives across publications. A process exit releases the OS
    # lock, so interruption never requires deleting a stale reservation.
    path = directory / ".mosaic-writer.lock"
    if path.is_symlink() or path.exists() and not path.is_file():
        raise ValueError("expected a regular memory lock")
    flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0)
    with os.fdopen(os.open(path, flags, 0o600), "r+b") as lock:
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl

            fcntl.flock(lock, fcntl.LOCK_EX)
        yield


class Memory:
    """An opt-in local directory. Never overwrite a source's first observation."""

    def __init__(self, folder, ws):
        self.folder = Path(folder)
        if self.folder.is_symlink() or self.folder.exists() and not self.folder.is_dir():
            raise ValueError("memory must be a directory, not a file or link")
        self.source = digest(ws.base)
        rows, _ = self._inventory()
        self.history = [r for r in rows if r["source"] != self.source and r["task"] != ws.key]

    def _inventory(self):
        size = 0
        rows = []
        for path in sorted(self.folder.glob("*.mosaic.json")):
            if not re.fullmatch(r"[0-9a-f]{64}\.mosaic\.json", path.name):
                continue
            if path.is_symlink() or not path.is_file():
                raise ValueError("expected a regular memory record")
            size += path.stat().st_size
            if size > 4_000_000:
                raise ValueError("memory exceeds 4 MB")
            (row,) = read(path)
            if not isinstance(row, dict) or row.get("source") != path.name[:64]:
                raise ValueError("memory record does not match its filename")
            rows.append(row)
        if rows:
            _counts(rows)
        return rows, size

    def finish(self, ledger, folder):
        report = ledger.report(folder.name)
        result = {"prior_sources": len(self.history), "saved": False}
        if not report["residual"] or report["status"] == "inconclusive":
            return result
        try:
            record = distill(ledger, folder / "report.json")
        except KnownSolution:
            return {**result, "known_solution": True}
        if not record["votes"]:
            return result
        if record["source"] != self.source:
            raise ValueError("source changed during learning")
        data = (canonical(record) + "\n").encode()
        dest = self.folder / (self.source + ".mosaic.json")
        self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        if self.folder.is_symlink():
            raise ValueError("memory directory changed")
        # The search can take hours. Use the inventory at publication,
        # not the source list that the search used for its suggestions.
        with _writer(self.folder):
            rows, size = self._inventory()
            if dest.exists():
                return {**result, "kept_first": True}
            if len(rows) >= 4096 or size + len(data) > 4_000_000:
                return {**result, "full": True}
            _counts([*rows, record])
            fd, temporary = tempfile.mkstemp(dir=self.folder)
            try:
                with os.fdopen(fd, "wb") as pending:
                    pending.write(data)
                    pending.flush()
                    os.fsync(pending.fileno())
                os.link(temporary, dest)
            finally:
                os.unlink(temporary)
            if dest.read_bytes() != data:
                raise ValueError("memory readback mismatch")
        return {**result, "saved": True, "votes": len(record["votes"])}
