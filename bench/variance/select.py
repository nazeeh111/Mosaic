"""Freeze one review order per group using only redacted patch texts.

Never applies or executes a diff. Inputs have no run order, outcome or model metadata.
"""

from __future__ import annotations

import argparse
import gzip
import json
import re
import time
from collections import Counter, defaultdict
from pathlib import Path

from ..evidence import require, sha

HERE = Path(__file__).resolve().parent
RESULTS = HERE.parent / "results"
BATCHES = {
    "python_spring2026": "0037bb78e069453c7103bbb6edb2013358c9ed97e8e759c387d69dcd750cb8fb",
    "multilingual_2026_07": "c22302996c73ce3ed1dd884a5bc4f838bf068de6f68bc19cfd01d158448c8821",
}
OTHER = re.compile(
    r"(^|[._/-])(tests?|specs?|testing|fixtures|__tests__|examples?)[_./-]|test\.java$"
    r"|(^|[._/-])(docs?|changes|changelog|md|rst|asciidoc|txt|readme)([._/-]|$)"
    r"|\.(lock|snap|json|svg|html|csv|ya?ml)$"
)
WORD = re.compile(r"[a-z_][a-z_0-9]*|\d+|[^\s]")


def changes(patch):
    """Collect distinct signed token triples and whole lines within source paths."""
    grams, lines = set(), set()
    path = None
    for line in patch.splitlines():
        if line.startswith("diff --git "):
            path = line.split(" b/")[-1]
            if OTHER.search(path.lower()):
                path = None
        elif path and line.startswith(("+", "-")) and not line.startswith(("+++", "---")):
            value = line[1:].strip()
            if value:
                sign = line[0]
                lines.add((path, sign, value))
                words = WORD.findall(value.lower())
                grams.update((path, sign, *w) for w in zip(words, words[1:], words[2:]))
    return frozenset(grams), frozenset(lines)


def intersections(options, references):
    union = frozenset().union(*references)
    return [len(a & union) for a in options]


def repeated(options, references, *, subtract_self=False):
    counts = Counter(w for b in references for w in b)
    return [sum(counts[w] - subtract_self for w in a) for a in options]


def order(scores, tiebreak=None):
    """The input has already been sorted by ascending patch content hash."""
    if tiebreak is None:
        tiebreak = [0] * len(scores)
    return sorted(range(len(scores)), key=lambda i: (-scores[i], -tiebreak[i], i))


def primary(options, peers):
    shared = intersections(options, peers)
    within = repeated(options, options, subtract_self=True)
    return order(shared, within), shared, within


def controls(own, others, wrong):
    options = [a for a, _ in own]
    peer = [a for group in others for a, _ in group]
    ranking, share, within = primary(options, peer)
    across = repeated(options, peer)
    pooled = [x + y for x, y in zip(within, across, strict=True)]
    support = [set().union(*(options[:j] + options[j + 1 :])) for j in range(len(options))]
    projected = [len(a & b) for a, b in zip(options, support, strict=True)]
    any_support = [len(a & (b | set().union(*peer))) for a, b in zip(options, support, strict=True)]
    other_lines = [b for group in others for _, b in group]
    one = [group[0][0] for group in others]
    scores = {
        "own": within,
        "own_union": projected,
        "size": list(map(len, options)),
        "peer": share,
        "lines": intersections([b for _, b in own], other_lines),
        "frequency": across,
        "pooled": pooled,
        "pooled_union": any_support,
        "one_total": intersections(options, one[:1]),
        "one_each": intersections(options, one),
        "first_group": intersections(options, [a for a, _ in others[0]] if others else []),
        "unrelated": intersections(options, wrong) if others else [0] * len(options),
    }
    orders = {
        k: order(v, None if k in {"own", "own_union", "size"} else within)
        for k, v in scores.items()
    }
    require(orders["peer"] == ranking, "primary order")
    return {"scores": scores, "orders": orders}


def nominate(batch):
    """No parsers for the labeled files are on this code path."""
    by_task = defaultdict(list)
    data = {}
    for g in batch:
        require(set(g) == {"key", "task", "issue", "patches"}, "unexpected selection fields")
        key = g["key"]
        ids = [sha(p.encode()) for p in g["patches"]]
        require(ids and ids == sorted(set(ids)) and key not in data, "anonymous candidate order")
        by_task[g["task"]].append(key)
        data[key] = {
            "task": g["task"],
            "patches": ids,
            "parts": [changes(p) for p in g["patches"]],
        }
    tasks = sorted(by_task)
    require(len(tasks) > 1, "unrelated issue control requires two tasks")
    output = {}
    for i, task in enumerate(tasks):
        wrong = [a for g in by_task[tasks[(i + 1) % len(tasks)]] for a, _ in data[g]["parts"]]
        group = sorted(by_task[task])
        for key in group:
            info = data[key]
            peers = [data[j]["parts"] for j in group if j != key]
            output[key] = {
                "task": task,
                "patches": info["patches"],
                **controls(info["parts"], peers, wrong),
            }
    return output


def record(root, panel):
    batch = json.loads(gzip.decompress((root / (panel + "-blind.json.gz")).read_bytes()))
    require(sha(batch) == BATCHES[panel], "blinded input changed")
    return {"input": BATCHES[panel], "rows": nominate(batch)}


def freeze(root, target):
    for panel in BATCHES:
        start = time.perf_counter()
        cpu = time.process_time()
        result = record(root, panel)
        cpu = time.process_time() - cpu
        elapsed = time.perf_counter() - start
        name = target / ("variance-" + panel + ".json.gz")
        if not name.exists():
            name.parent.mkdir(parents=True, exist_ok=True)
            body = json.dumps(result, sort_keys=True, separators=(",", ":")).encode()
            with name.open("xb") as file:
                file.write(gzip.compress(body, mtime=0))
        require(json.loads(gzip.decompress(name.read_bytes())) == result, "selection changed")
        print(panel, sha(result), len(result["rows"]), f"wall={elapsed:.4f}s cpu={cpu:.4f}s")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("target", type=Path)
    args = parser.parse_args()
    freeze(args.root, args.target)
