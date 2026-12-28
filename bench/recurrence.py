"""Text-only screen of recurring single-line edit alternatives in public failures."""

from __future__ import annotations

import argparse
import re
import time
from collections import Counter, defaultdict
from pathlib import Path

from mosaic.edits import edits
from mosaic.workspace import digest, path_ok

from .evidence import save
from .sources import DATA, manifest, read_predictions

ROSTER = "20241028_agentless-1.5_gpt4o"
BAD = (
    "test_errored",
    "test_timeout",
    "install_fail",
    "reset_failed",
    "no_apply",
    "no_generation",
    "no_logs",
)


def blocks(text):
    """Return hunks as aligned runs of removed and inserted physical lines."""
    if re.search(
        r"^(?:new file|deleted file|rename |copy |old mode|new mode|GIT binary)", text, re.MULTILINE
    ):
        raise ValueError("unsupported")
    paths = re.findall(r"^--- a/([^\n\t]+)(?:\t[^\n]*)?\n\+\+\+ b/([^\n\t]+)", text, re.MULTILINE)
    if not paths or any(a != b for a, b in paths) or len(paths) != text.count("\n+++ "):
        raise ValueError("headers")
    for p, _ in paths:
        if not path_ok(p) or not p.endswith(".py"):
            raise ValueError("other_file")
        if re.search(r"(^|/)(tests?|[^/]+_tests)/|(^|/)(test_|tests?\.py$)|_test\.py$", p):
            raise ValueError("tests")
    result = []
    path = None
    active = False
    old, new = [], []

    def flush():
        if old or new:
            result.append((path, old.copy(), new.copy()))
            old.clear()
            new.clear()

    for line in text.split("\n"):
        if line.startswith(("diff --git ", "--- a/")):
            flush()
            active = False
        elif line.startswith("+++ b/"):
            path = line[6:].split("\t")[0]
        elif line.startswith("@@ "):
            flush()
            if not path:
                raise ValueError("headers")
            active = True
        elif active:
            if line.startswith("-"):
                old.append(line[1:])
            elif line.startswith("+"):
                new.append(line[1:])
            else:
                flush()
    flush()
    if not result:
        raise ValueError("empty")
    return result


def collect(text):
    pairs = set()
    whole = set()
    defaults = set()
    raises = set()
    for path, old, new in blocks(text):
        raises.update(digest([path, s]) for s in old if re.match(r"^\s*raise\b", s))
        if len(old) != len(new):
            continue
        for a, z in zip(old, new, strict=True):
            if a == z or not a.strip() or not z.strip() or max(len(a), len(z)) > 4096:
                continue
            whole.add(digest([path, *sorted((a, z))]))
            for edit in edits(path, a, z):
                alt = a[: edit.start] + edit.text + a[edit.end :]
                if not alt.strip() or a == alt:
                    continue
                key = digest(["line-pair-v1", path, *sorted((a, alt))])
                pairs.add(key)
                if (
                    edit.start == edit.end
                    and re.fullmatch(r"[ \t]*=[ \t]*(None|True|False)", edit.text)
                    and re.match(r"^\s*def\s+\w+\s*\(", a)
                    and re.match(r"^\s*,?\s*\)", a[edit.end :])
                ):
                    defaults.add(key)
    return pairs, whole, defaults, raises


def screen(include_unconfirmed=False, *, observe=None):
    start = time.monotonic()
    lock = manifest(expanded=True)
    _, roster, counts, _ = next(
        read_predictions({"submissions": {ROSTER: lock["submissions"][ROSTER]}})
    )
    if len(roster) != 500 or max(counts.values()) != 1:
        raise ValueError("unexpected roster")
    order = sorted(roster)
    reasons = Counter()
    seen = defaultdict(set)
    fields = ("token", "line", "default", "raise")
    per = {key: {case: Counter() for case in order} for key in fields}
    confirmed = 0
    unconfirmed = 0
    for _, predictions, counts, labels in read_predictions(lock):
        applied = labels.get("applied")
        if applied is None and not include_unconfirmed:
            reasons["unknown_application"] += len(order)
            continue
        failures = set(applied if applied is not None else order) - set(labels["resolved"])
        for category in BAD:
            failures.difference_update(labels.get(category, ()))
        for case in order:
            value = predictions.get(case)
            if case not in failures:
                reasons["other_outcome"] += 1
                continue
            if not value or counts[case] != 1:
                reasons["missing_or_ambiguous"] += 1
                continue
            if len(value) > 12000:
                reasons["size"] += 1
                continue
            try:
                items = collect(value)
            except ValueError as exc:
                reasons[str(exc)] += 1
                continue
            reasons["eligible"] += 1
            if applied is None:
                unconfirmed += 1
            else:
                confirmed += 1
            key = digest(value.encode())
            if key not in seen[case]:
                seen[case].add(key)
                if observe:
                    observe(case, key, value)
                for name, collection in zip(fields, items, strict=True):
                    per[name][case].update(collection)
    rows = {case: {"distinct": len(seen[case])} for case in order}
    for field, groups in per.items():
        freq = Counter(
            (case.rsplit("-", 1)[0], k) for case, signals in groups.items() for k in signals
        )
        for case, signals in groups.items():
            repeated = {k for k, n in signals.items() if n >= 2}
            if field in ("default", "raise"):
                rows[case][field] = len(repeated)
            else:
                matches = sum(freq[case.rsplit("-", 1)[0], k] >= 2 for k in signals)
                rows[case][field] = [len(signals), len(repeated), matches]
    return {
        "archives": len(lock["submissions"]),
        "issues": len(order),
        "sources": digest(lock["submissions"]),
        "counts": dict(reasons),
        "applications": {"reported": confirmed, "unconfirmed": unconfirmed},
        "rows": rows,
        "seconds": time.monotonic() - start,
        "model_calls": 0,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--include-unconfirmed", action="store_true")
    p.add_argument("--out", type=Path, default=DATA / "recurrence.json")
    args = p.parse_args()
    data = screen(args.include_unconfirmed)
    save(args.out, data)
    records = data["rows"]
    print(
        data["counts"],
        "unique",
        sum(r["distinct"] for r in records.values()),
        "issues",
        sum(bool(r["distinct"]) for r in records.values()),
    )
    for k in ("token", "line"):
        print(
            k,
            [sum(r[k][j] > 0 for r in records.values()) for j in range(3)],
            [sum(r[k][j] for r in records.values()) for j in range(3)],
        )
    for k in ("default", "raise"):
        print(
            k,
            len([n for n, r in records.items() if r[k]]),
            [n for n, r in records.items() if r[k]][:25],
        )
    print("time", data["seconds"])
