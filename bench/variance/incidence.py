"""Independently recompute anonymous overlap counts, with no selector or grade imports.

The histogram for one issue counts triples by the exact set of proposals
that contain them. Bit positions follow sorted (group key, patch hash).
No source paths, tokens, issue texts or line numbers are written.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from ..evidence import require, sha
from ..verify_fresh import read_gz

FROZEN = {
    "python_spring2026": "fdf06b3dfc7d95be921f79020962ceaa5bb5c3727e0f404cb08d20c02528085f",
    "multilingual_2026_07": "2696736ff79e2e9a6542980355268cb17daa93d180afdee2f30fe267fdd6da56",
}


COUNTS = {
    "python_spring2026": "9e550b58d703e43d19663cf49ae835fe1317c1fcfc2743f35f894076f72ab74a",
    "multilingual_2026_07": "2884bb14746159f9b6cf9f66e6d7a037413b4fae3296d5768eeb1a5138c1c614",
}


def frozen(panel):
    root = Path(__file__).resolve().parents[1] / "results"
    plan = read_gz(root / ("variance-" + panel + ".json.gz"))
    matrix = read_gz(root / ("overlap-" + panel + ".json.gz"))
    require(sha(plan) == FROZEN[panel] and sha(matrix) == COUNTS[panel], "changed selection")
    rows = plan["rows"]
    check(rows, matrix)
    return rows, matrix


def source(path):
    p = path.lower()
    labels = re.split(r"[/._-]", p)
    if p.endswith(
        ("test.java", ".lock", ".snap", ".json", ".svg", ".html", ".csv", ".yml", ".yaml")
    ):
        return False
    if re.search(r"(?:^|[./_-])__tests__[./_-]", p):
        return False
    if set(labels[:-1]) & {
        "test",
        "tests",
        "spec",
        "specs",
        "testing",
        "fixtures",
        "example",
        "examples",
    }:
        return False
    return not (
        set(labels)
        & {"doc", "docs", "changes", "changelog", "md", "rst", "asciidoc", "txt", "readme"}
    )


def atoms(patch):
    path = None
    for line in patch.splitlines():
        if line[:11] == "diff --git ":
            new = line.rpartition(" b/")[-1]
            path = new if source(new) else None
        elif path and line and line[0] in "+-" and line[:3] not in ("+++", "---"):
            words = re.findall(r"[a-z_][a-z0-9_]*|\d+|\S", line[1:].lower())
            for end in range(3, len(words) + 1):
                yield (path, line[0], *words[end - 3 : end])


def histogram(texts):
    bitsets = defaultdict(int)
    for j, text in enumerate(texts):
        for unit in atoms(text):
            bitsets[unit] |= 1 << j
    return sorted([m, n] for m, n in Counter(bitsets.values()).items())


def index(rows):
    tasks = defaultdict(list)
    for key in sorted(rows):
        tasks[rows[key]["task"]].append(key)
    return tasks


def blocks(keys, rows):
    offset = 0
    ranges = {}
    for key in keys:
        n = len(rows[key]["patches"])
        ranges[key] = range(offset, offset + n)
        offset += n
    return ranges


def mask(r):
    return sum(1 << j for j in r)


def support(hist, candidates, peers, *, frequency=False):
    return [
        sum(
            count * ((set_ & peers).bit_count() if frequency else 1)
            for set_, count in hist
            if set_ & (1 << j) and set_ & peers
        )
        for j in candidates
    ]


def check(rows, matrix):
    tasks = index(rows)
    require(set(tasks) == set(matrix), "issue coverage")
    for task, keys in tasks.items():
        parts = blocks(keys, rows)
        total = sum(map(len, parts.values()))
        full = (1 << total) - 1
        hist = matrix[task]
        require(
            all(type(m) is int and 0 < m <= full and type(n) is int and n > 0 for m, n in hist)
            and [m for m, _ in hist] == sorted({m for m, _ in hist}),
            "anonymous support counts",
        )
        for key in keys:
            mine = parts[key]
            self_ = mask(mine)
            others = full ^ self_
            sizes = support(hist, mine, self_)
            own = [
                v - n
                for v, n in zip(support(hist, mine, self_, frequency=True), sizes, strict=True)
            ]
            across = support(hist, mine, others, frequency=True)
            peer = support(hist, mine, others)
            one_each = [r.start for k, r in parts.items() if k != key]
            first = next((r for k, r in parts.items() if k != key), ())
            checks = {
                "size": sizes,
                "peer": peer,
                "frequency": across,
                "own": own,
                "pooled": [v + w for v, w in zip(own, across, strict=True)],
                "own_union": [support(hist, [j], self_ ^ (1 << j))[0] for j in mine],
                "pooled_union": [support(hist, [j], full ^ (1 << j))[0] for j in mine],
                "first_group": support(hist, mine, mask(first)),
                "one_total": support(hist, mine, mask(one_each[:1])),
                "one_each": support(hist, mine, mask(one_each)),
            }
            row = rows[key]
            require(
                set(row["scores"]) == set(row["orders"]) == set(checks) | {"lines", "unrelated"},
                "controls",
            )
            for name, values in row["scores"].items():
                require(
                    len(values) == len(mine) and all(type(s) is int and s >= 0 for s in values),
                    "scores",
                )
                if name in checks:
                    require(values == checks[name], "counts for " + name)
                ties = [0] * len(mine) if name in {"own", "own_union", "size"} else own
                expected = sorted(
                    range(len(mine)), key=lambda j: (-values[j], -ties[j], row["patches"][j])
                )
                require(expected == row["orders"][name], "rank for " + name)


def reconstruct(batch, plan):
    require(sha(batch) == plan["input"], "different inputs")
    rows = plan["rows"]
    lookup = {q["key"]: q for q in batch}
    require(len(batch) == len(rows) and set(rows) == set(lookup), "group coverage")
    matrix = {}
    for task, keys in index(rows).items():
        texts = []
        for key in keys:
            q = lookup[key]
            hashes = [hashlib.sha256(p.encode()).hexdigest() for p in q["patches"]]
            require(
                rows[key]["patches"] == sorted(set(hashes)) == hashes and q["task"] == task,
                "patches",
            )
            texts.extend(q["patches"])
        matrix[task] = histogram(texts)
    check(rows, matrix)
    return matrix


def run(root, target):
    for panel, seal in FROZEN.items():
        plan = read_gz(target / ("variance-" + panel + ".json.gz"))
        require(sha(plan) == seal, "different nominations")
        matrix = reconstruct(read_gz(root / (panel + "-blind.json.gz")), plan)
        require(sha(matrix) == COUNTS[panel], "count identity")
        path = target / ("overlap-" + panel + ".json.gz")
        if not path.exists():
            with path.open("xb") as out:
                out.write(
                    gzip.compress(
                        json.dumps(matrix, sort_keys=True, separators=(",", ":")).encode(), mtime=0
                    )
                )
        require(read_gz(path) == matrix, "overlap changed")
        print(
            panel,
            len(matrix),
            sum(sum(n for m, n in h) for h in matrix.values()),
            sha(matrix),
            flush=True,
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("target", type=Path)
    a = p.parse_args()
    run(a.root, a.target)
