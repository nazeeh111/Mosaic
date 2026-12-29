"""Text-only screen for changed tokens from the controlled study in archived submissions."""

from __future__ import annotations

import io
import json
import tokenize
from collections import Counter, defaultdict
from pathlib import Path

from mosaic.edits import edits

from .evidence import require, sha
from .kernels import TOGGLE
from .learned_order import key, offsets
from .learned_order_check import load
from .recurrence import BAD, ROSTER, blocks
from .sources import manifest, read_predictions


def tokens(line):
    try:
        seq = tokenize.generate_tokens(io.StringIO(line.strip() + "\n").readline)
        return [
            t.string
            for t in seq
            if t.type in (tokenize.OP, tokenize.NAME, tokenize.NUMBER, tokenize.STRING)
        ]
    except (IndentationError, tokenize.TokenError, SyntaxError, ValueError):
        return []


def replacements(patch):
    """Require a standalone reversible substitution and one corresponding diff atom."""
    for path, left, right in blocks(patch):
        if len(left) != len(right):
            continue
        for old, new in zip(left, right, strict=True):
            if not old.strip() or not new.strip() or old == new or max(len(old), len(new)) > 4096:
                continue
            a, b = tokens(old), tokens(new)
            if not a or len(a) != len(b):
                continue
            delta = [(x, y) for x, y in zip(a, b) if x != y]
            if len(delta) != 1 or TOGGLE.get(delta[0][0]) != delta[0][1]:
                continue
            changes = list(edits(path, old, new))
            if len(changes) == 1:
                label = key(old, changes[0])
                if label:
                    yield label


def summary(cases, primary):
    counts = Counter()
    for records in cases.values():
        accepted = [weights for applied, weights in records.values() if applied or not primary]
        if not accepted:
            continue
        counts["issues"] += 1
        counts["distinct"] += len(accepted)
        counts["multiple"] += len(accepted) > 1
        counts["matched_patches"] += sum(bool(weights) for weights in accepted)
        counts["weighted_patches"] += sum(any(weights) for weights in accepted)
    return counts


def scan(book):
    lock = manifest(expanded=True)
    _, roster, counts, _ = next(
        read_predictions({"submissions": {ROSTER: lock["submissions"][ROSTER]}})
    )
    require(len(roster) == 500 and max(counts.values()) == 1, "task roster")
    cohort = [n for n in roster if n.partition("__")[0] not in ("sympy", "redis")]
    rows = defaultdict(dict)
    for _, inputs, counts, labels in read_predictions(lock):
        applied = labels.get("applied")
        candidates = set(applied if applied is not None else cohort) - set(labels["resolved"])
        for field in BAD:
            candidates.difference_update(labels.get(field, ()))
        for n in cohort:
            if n not in candidates or counts[n] != 1 or not inputs.get(n) or len(inputs[n]) > 12000:
                continue
            try:
                changed = list(replacements(inputs[n]))
            except ValueError:
                continue
            h = sha(inputs[n].encode())
            known = applied is not None or rows[n].get(h, (False, []))[0]
            rows[n][h] = (known, list(offsets(changed, book).values()))
    return {"cohort": len(cohort), "applied": summary(rows, True), "broader": summary(rows, False)}


if __name__ == "__main__":
    public = load(Path(__file__).parent / "results" / "learned-order-public.json.gz")
    print(json.dumps(scan(public["training"]["priors"]["votes"]["book"]), indent=2))
