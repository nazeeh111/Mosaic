"""Compare progress hints and transferable retention votes on disjoint functions."""

from __future__ import annotations

import argparse
import datetime
import json
from collections import Counter, defaultdict
from pathlib import Path

from mosaic.distance import LIMIT
from mosaic.edits import Space
from mosaic.engine import solve
from mosaic.workspace import canonical, digest

from .controlled import elapsed, timer
from .evidence import read, require
from .experience import NAMES, PATH, PRIVATE, TARGET
from .kernels import DEVELOPMENT, FRESH, TRANSFER, Kernel, evaluate, function, walk
from .sources import DATA
from .study import atomic

TRAIN = (*range(7100, 7124), *range(33003, 33035))
TEST = range(27800, 27824)
PANEL = TRANSFER + FRESH
METHODS = (
    "select",
    "whole",
    "consensus",
    "greedy",
    "evolve",
    "random",
    "additive",
    "paired",
    "frozen",
    "adaptive",
    "direct",
    "kept",
    "learned",
    "binary",
    "scalar",
    "distance",
)


def difference(a, b):
    if a == b:
        return 0
    if type(a) is not type(b):
        return LIMIT
    if isinstance(a, (list, tuple)):
        delta = sum(difference(v, w) for v, w in zip(a, b)) + LIMIT * abs(len(a) - len(b))
        return max(1, round(delta / max(len(a), len(b))))
    if isinstance(a, str):
        common = sum((Counter(a) & Counter(b)).values())
        same = sum(v == w for v, w in zip(a, b))
        return max(1, LIMIT - round(LIMIT * (common + same) / (2 * max(len(a), len(b)))))
    if isinstance(a, datetime.date):
        return min(LIMIT, abs((a - b).days) * 10 + 1)
    if isinstance(a, (float, int)):
        return max(1, round(LIMIT * abs(a - b) / (1 + abs(a) + abs(b))))
    return LIMIT


def observed(k, text):
    fn = function(text, k.fn, k.env)
    vector = []
    passed = 0
    for i, (args, expected) in enumerate(k.public):
        actual = evaluate(fn, args)
        if actual == expected:
            passed |= 1 << i
            vector.append(0)
        elif actual[0] != expected[0] or actual[0] == "error":
            vector.append(LIMIT)
        else:
            vector.append(difference(actual[1], expected[1]))
    return {"passed": passed, "distance": vector}


def generate(k, seed):
    start = timer()
    base = k.broken(seed)
    runs = [walk(base, k.sites, i, seed, k.measure) for i in range(4)]
    inputs = list(dict.fromkeys(t for path in runs for t in path))
    return base, runs, inputs, elapsed(start)


def support(space, runs):
    # One vote per worker, even if a line occurred in many earlier versions.
    result = {}
    for bit in space.items:
        kept = sum(bool(path[-1] & bit) for path in runs)
        dropped = sum(not path[-1] & bit and any(m & bit for m in path) for path in runs)
        result[bit] = (kept, dropped)
    return result


def matched(rows, b):
    return [(r, rows[m | b]) for m, r in rows.items() if not m & b and m | b in rows]


def contexts(yes, no):
    return f"exact:{yes}/{no}", f"coarse:{int(yes > 0)}/{int(no > 0)}"


def teach(rows, counts):
    votes = {}
    for b, (yes, no) in counts.items():
        pairs = matched(rows, b)
        gain = sum((v & ~u).bit_count() for u, v in pairs)
        loss = sum((u & ~v).bit_count() for u, v in pairs)
        if bool(gain) != bool(loss):
            votes[b] = [yes, no, int(gain > loss)]
    return votes


def training(out, pin):
    start = timer()
    history = []
    sources = set()
    counts = defaultdict(lambda: [0, 0])
    for name in DEVELOPMENT:
        k = Kernel(name)
        for seed in TRAIN:
            base, runs, inputs, _ = generate(k, seed)
            space = Space({PATH: base}, [{PATH: t} for t in inputs])
            index = dict(zip(inputs, space.originals, strict=True))
            paths = [[index[t] for t in path] for path in runs]
            rows = {0: k.measure(base), **{m: k.measure(t) for t, m in index.items()}}
            votes = {}
            key = digest(base)
            if key not in sources and TARGET not in rows.values():
                sources.add(key)
                votes = teach(rows, support(space, paths))
            for yes, no, answer in votes.values():
                for c in contexts(yes, no):
                    counts[c][answer] += 1
            history.append([name, seed, key, paths, list(rows.items()), list(votes.items())])
    result = {
        "labels": dict(counts),
        "distinct": len(sources),
        "records": history,
        "cost": elapsed(start),
    }
    result["pin"] = pin
    result["record"] = digest(result)
    atomic(out / "training.json", result)
    return result


def rank(rows, counts, method, book):
    anchor = min(rows, key=lambda m: (-rows[m].bit_count(), m.bit_count(), m))
    values = {}
    for b, (yes, no) in counts.items():
        pairs = matched(rows, b)
        gain = sum((v & ~u).bit_count() for u, v in pairs)
        loss = sum((u & ~v).bit_count() for u, v in pairs)
        high = max((v.bit_count() for m, v in rows.items() if m & b), default=0)
        low = max(v.bit_count() for m, v in rows.items() if not m & b)
        bias = 0
        if method == "kept":
            bias = (yes - no) / max(1, yes + no)
        elif method == "learned":
            for c in contexts(yes, no):
                down, up = book.get(c, [0, 0])
                bias += 0.5 * (up - down) / (up + down + 4)
        values[b] = (
            (gain - loss) / max(1, gain + loss)
            + 0.25 * (high - low) / max(1, high, low)
            + 0.4 * bias
        )
    m = sum(b for b, v in values.items() if v > 0 or (not v and anchor & b))
    if m not in rows:
        return m
    for a in sorted(rows, key=lambda m: (-rows[m].bit_count(), m.bit_count(), m)):
        choices = [a ^ b for b in values if a ^ b not in rows]
        if choices:
            return max(
                choices,
                key=lambda t: (
                    round(values[t ^ a] * (1 - 2 * bool(a & (t ^ a))), 6),
                    -t.bit_count(),
                    -t,
                ),
            )
    return None


def method_trial(k, seed, base, runs, inputs, method, book):
    start = timer()
    space = Space({PATH: base}, [{PATH: t} for t in inputs])
    require(
        space.full == (1 << len(space.items)) - 1 and not any(space.conflicts.values()),
        "expected binary choices",
    )

    def measure(tree, role):
        if method in {"distance", "scalar"}:
            return observed(k, tree[PATH])
        passed = k.measure(tree[PATH])
        if method == "binary":
            return {
                "passed": passed,
                "distance": [0 if passed & (1 << j) else LIMIT for j in range(len(NAMES))],
            }
        return {"passed": passed}

    custom = method in {"direct", "kept", "learned", "scalar"}
    which = "adaptive" if custom or method in {"select", "binary", "distance"} else method
    plan = solve(
        space,
        NAMES,
        measure,
        budget=0 if custom or method == "select" else 8,
        method=which,
        seed=seed,
        distance=method in {"distance", "binary"},
    )
    trace = plan["trace"]
    answer = plan["winner"]
    if custom and answer is None:
        index = dict(zip(inputs, space.originals, strict=True))
        paths = [[index[t] for t in path] for path in runs]
        counts = support(space, paths)
        for _ in range(8):
            rows = {r["mask"]: r["passed"] for r in trace}
            if method == "scalar":
                # A fixed-order hill climber with the same distance information.
                ordered = sorted(
                    trace,
                    key=lambda r: (
                        -r["passed"].bit_count(),
                        sum(r["distance"]),
                        r["mask"].bit_count(),
                        r["mask"],
                    ),
                )
                m = next(
                    (
                        r["mask"] ^ b
                        for r in ordered
                        for b in space.items
                        if r["mask"] ^ b not in rows
                    ),
                    None,
                )
            else:
                m = rank(rows, counts, method, book)
            if m is None:
                break
            require(m not in rows and space.valid(m), "invalid comparison proposal")
            tree = space.render(m)
            rec = measure(tree, "search")
            trace.append({"mask": m, "tree": digest(tree), "role": "search", **rec})
            if rec["passed"] == TARGET:
                answer = m
                break
    text = space.render(answer)[PATH] if answer is not None else None
    cost = elapsed(start)
    hit = sum(r["role"] == "search" for r in trace) if answer is not None else None
    return (
        {
            "answer": answer,
            "first": hit,
            "hash": digest(text) if text is not None else None,
            "trace": [[r["mask"], r["passed"]] for r in trace],
            "search": cost,
        },
        text,
        trace,
    )


def episode(k, seed, book):
    base, runs, inputs, generation = generate(k, seed)
    answers = {}
    decisions = {}
    hints = {}
    shift = seed % len(METHODS)
    for m in METHODS[shift:] + METHODS[:shift]:
        decisions[m], answers[m], trace = method_trial(k, seed, base, runs, inputs, m, book)
        if m in {"distance", "scalar"}:
            for r in trace:
                previous = hints.setdefault(str(r["mask"]), r["distance"])
                require(previous == r["distance"], "distance drift")
    # Do not inspect a private outcome until all methods have stopped.
    start = timer()

    def accepts(t):
        return k.measure(t) == TARGET and k.measure(t, True) == PRIVATE

    require(k.measure(base) != TARGET and accepts(k.text), "invalid controls")
    passing = [digest(t) for t in inputs if accepts(t)]
    controls = elapsed(start)
    for m, t in answers.items():
        start = timer()
        passed = t is not None and accepts(t)
        decisions[m].update(
            accepted=passed,
            exact=t == k.text,
            novel=passed and not passing and t != base and t not in inputs,
            gate=elapsed(start),
        )
    return {
        "seed": seed,
        "name": k.name,
        "source": digest(base),
        "inputs": len(inputs),
        "generation": generation,
        "steps": sum(map(len, runs)),
        "passing": passing,
        "controls": controls,
        "methods": decisions,
        "hints": hints,
        "model_calls": 0,
        "inference_usd": 0,
    }


def run(out, dev):
    out.mkdir(parents=True, exist_ok=True)
    root = Path(__file__).resolve().parent
    sources = [
        Path(__file__),
        root / "kernels.py",
        root / "kernels.json",
        root / "experience.py",
        root / "controlled.py",
        *sorted((root.parent / "mosaic").glob("*.py")),
    ]
    pin = digest({p.name: digest(p.read_bytes()) for p in sources})
    state = out / "training.json"
    if state.exists():
        fitted = read(state)
        record = fitted.pop("record")
        require(record == digest(fitted) and fitted["pin"] == pin, "training changed on resume")
    else:
        fitted = training(out, pin)
    for name in DEVELOPMENT if dev else PANEL:
        path = out / (name + ".jsonl")
        start = timer()
        k = Kernel(name)
        setup = elapsed(start)
        seeds = TRAIN[:2] if dev else TEST
        done = []
        if path.exists():
            for line in path.read_text().splitlines():
                row = json.loads(line)
                sig = row.pop("record")
                require(
                    sig == digest(row)
                    and row["pin"] == pin
                    and row["seed"] == seeds[len(done)]
                    and row["name"] == name
                    and row["book"] == digest(fitted["labels"]),
                    "invalid checkpoint",
                )
                done.append(row)
        with path.open("a") as f:
            for seed in seeds[len(done) :]:
                row = episode(k, seed, fitted["labels"])
                row.update(pin=pin, book=digest(fitted["labels"]), setup=None if done else setup)
                print(canonical({**row, "record": digest(row)}), file=f, flush=True)
                done.append(row)
        print(
            name,
            len(done),
            sum(not d["passing"] for d in done),
            {m: sum(d["methods"][m]["novel"] for d in done) for m in METHODS},
            flush=True,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DATA / "distances")
    parser.add_argument("--dev", action="store_true")
    args = parser.parse_args()
    run(args.out, args.dev)
