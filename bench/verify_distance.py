"""Verify the full transfer panel independently of search, with optional native reexecution."""

from __future__ import annotations

import argparse
import collections
import gzip
import itertools
import json
import math
from fractions import Fraction
from pathlib import Path

from .verify_experience import PUBLIC, SITES, check, regenerate, score, sha

FILE = Path(__file__).with_name("results") / "distance.json.gz"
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
DEV = ("calendar", "help", "ranges")
TRAIN = [*range(7100, 7124), *range(33003, 33035)]
TEST = range(27800, 27824)


def cost(row):
    check(
        set(row) == {"cpu", "wall"} and all(math.isfinite(v) and v >= 0 for v in row.values()),
        "invalid cost",
    )
    return collections.Counter(row)


def integrity(row):
    check(sha({k: v for k, v in row.items() if k != "record"}) == row["record"], "corrupt record")


def powers(v):
    return [1 << i for i in range(v.bit_length()) if v >> i & 1]


def revisit(k, seed):
    base, originals, render, _ = regenerate(k, seed)
    initial = {m: score(render(m), k) for m in dict.fromkeys([0, *originals])}
    return base, originals, render, initial


def teaching(fit, live):
    integrity(fit)
    book = collections.defaultdict(lambda: [0, 0])
    seen = set()
    rows = fit["records"]
    check(
        [(r[0], r[1]) for r in rows] == list(itertools.product(DEV, TRAIN)), "training assignment"
    )
    previous = None
    for name, seed, source, paths, values, recorded in rows:
        outcomes = dict(values)
        initial = list(dict.fromkeys([0, *itertools.chain.from_iterable(paths)]))
        check(list(outcomes) == initial and len(outcomes) == len(values), "training inputs")
        if live:
            from .kernels import Kernel, walk

            if previous != name:
                k = Kernel(name)
                previous = name
            base, originals, render, observed = revisit(k, seed)
            check(source == sha(base), "wrong training source")
            check(outcomes == {m: pair[0] for m, pair in observed.items()}, "training verdicts")
            inverse = {render(m): m for m in originals}
            for i, path in enumerate(paths):
                check(
                    path == [inverse[t] for t in walk(base, k.sites, i, seed, k.measure)],
                    "worker history",
                )
        votes = {}
        if source not in seen and PUBLIC not in outcomes.values():
            seen.add(source)
            for b in powers(sum(1 << i for i in range(max(initial).bit_length()))):
                pairs = [
                    (outcomes[m ^ b], outcomes[m]) for m in initial if m & b and m ^ b in outcomes
                ]
                up = any(q & ~p for p, q in pairs)
                down = any(p & ~q for p, q in pairs)
                if up == down:
                    continue
                exposed = [p for p in paths if any(m & b for m in p)]
                kept = sum(bool(p[-1] & b) for p in exposed)
                dropped = len(exposed) - kept
                votes[b] = [kept, dropped, int(up)]
                book[f"exact:{kept}/{dropped}"][int(up)] += 1
                book[f"coarse:{int(kept > 0)}/{int(dropped > 0)}"][int(up)] += 1
        check(votes == dict(recorded) and len(votes) == len(recorded), "training votes")
    check(book == fit["labels"] and len(seen) == fit["distinct"], "wrong historical counts")
    return seen


def recheck_choice(rows, vectors, edits):
    # Reverse the perspective of the planner. For each potential neighbor
    # collect interventions that ended on its side of the changed bit.
    anchors = sorted(rows, key=lambda a: (-rows[a].bit_count(), sum(vectors[a]), a.bit_count(), a))
    for a in anchors:
        ranked = []
        for b in edits:
            m = a ^ b
            if m in rows:
                continue
            wins = losses = n = 0
            for q in rows:
                p = q ^ b
                if (q ^ m) & b or p not in rows:
                    continue
                n += 1
                for left, right, bound in zip(vectors[p], vectors[q], vectors[a], strict=True):
                    wins += min(bound, max(left - right, 0))
                    losses += max(right - left, 0)
            net = wins - losses
            ranked.append(
                (Fraction(-net, max(1, wins + losses)), Fraction(-net, max(1, n)), m.bit_count(), m)
            )
        if ranked:
            return min(ranked)[-1]
    return None


def verify(fit, rows, live=False, sites=SITES):
    taught = teaching(fit, live)
    check(
        [(r["name"], r["seed"]) for r in rows] == list(itertools.product(sites, TEST)),
        "transfer roster",
    )
    by_method = {k: collections.Counter() for k in METHODS}
    by_method["learned"].update(cost(fit["cost"]))
    previous = None
    counts = collections.Counter()
    seen = set()
    for row in rows:
        name = row["name"]
        integrity(row)
        check(row["pin"] == fit["pin"] and row["book"] == sha(fit["labels"]), "training identity")
        check(
            row["source"] not in taught and row["model_calls"] == row["inference_usd"] == 0,
            "training leak or inference",
        )
        check(row["steps"] == (20 if name == "truncate" else 24), "worker steps")
        check((row["setup"] is not None) == (row["seed"] == TEST.start), "setup timing")
        if row["setup"]:
            cost(row["setup"])
        methods = row["methods"]
        check(set(methods) == set(METHODS), "missing policy")
        original = methods["select"]["trace"]
        masks = [m for m, _ in original]
        check(
            masks[0] == 0 and len(masks) == len(set(masks)) and original[0][1] != PUBLIC,
            "negative control",
        )
        if live:
            from .kernels import Kernel

            if previous != name:
                k = Kernel(name)
                previous = name
                check(score(k.text, k) == (PUBLIC, True), "positive control")
            base, originals, render, observed = revisit(k, row["seed"])
            check(
                sha(base) == row["source"]
                and masks == list(observed)
                and len(originals) == row["inputs"],
                "original programs",
            )
            check(
                row["passing"] == [sha(render(m)) for m in originals if observed[m][1]],
                "original outcomes",
            )
        common = cost(row["controls"]) + cost(row["generation"])
        all_edits = [1 << i for i in range(max(masks).bit_length())]
        table = {}
        hinted = set()
        for m, trial in methods.items():
            trace = trial["trace"]
            extra = len(trace) - len(original)
            check(
                trace[: len(original)] == original
                and 0 <= extra <= 8
                and len(dict(trace)) == len(trace),
                "trace order or budget",
            )
            answer = next((v for v, r in trace if r == PUBLIC), None)
            hit = 0 if answer in masks else extra if answer is not None else None
            check((answer, hit) == (trial["answer"], trial["first"]), "unreported solution")
            check(
                answer is None or (not extra if answer in masks else answer == trace[-1][0]),
                "stopped late",
            )
            if live:
                check(
                    trial["hash"] == (sha(render(answer)) if answer is not None else None),
                    "candidate hash",
                )
                check(
                    trial["exact"] == (answer is not None and render(answer) == k.text),
                    "exact restoration",
                )
            delivered = trial["accepted"]
            check(not delivered or answer is not None, "empty success")
            novel = delivered and not row["passing"] and answer not in masks
            check(novel == trial["novel"], "wrong attribution")
            history = {}
            vectors = {}
            for pos, (candidate, value) in enumerate(trace):
                check(
                    0 <= candidate < 1 << len(all_edits) and 0 <= value <= PUBLIC,
                    "unknown edit or check",
                )
                check(table.setdefault(candidate, value) == value, "contradictory outcome")
                if live:
                    if candidate not in observed:
                        observed[candidate] = score(render(candidate), k)
                    check(observed[candidate][0] == value, "public replay differs")
                if m in {"distance", "scalar", "binary"}:
                    if m == "binary":
                        gaps = [0 if (value >> i & 1) else 10000 for i in range(48)]
                    else:
                        hints = row["hints"]
                        gaps = hints[str(candidate)]
                        hinted.add(str(candidate))
                        check(
                            len(gaps) == 48
                            and all(type(x) is int and 0 <= x <= 10000 for x in gaps),
                            "bad gap",
                        )
                        check(
                            sum(1 << i for i, v in enumerate(gaps) if not v) == value,
                            "inconsistent gap",
                        )
                    if (
                        m != "scalar"
                        and pos >= len(masks)
                        and any((v ^ b) in history for v in history for b in all_edits)
                    ):
                        check(
                            recheck_choice(history, vectors, all_edits) == candidate,
                            "ranking changed",
                        )
                    vectors[candidate] = gaps
                    history[candidate] = value
            if live:
                check(
                    delivered == (answer is not None and observed[answer][1]),
                    "independent replay differs",
                )
            summary = by_method[m]
            summary.update(common + cost(trial["gate"]) + cost(trial["search"]))
            summary.update(
                new=int(novel),
                first=int(novel and hit == 1),
                queries=extra,
                programs=len(trace),
                miss=int(not row["passing"] and not novel),
                exact=int(novel and trial["exact"]),
                rejected=int(answer is not None and not delivered),
            )
            if not row["passing"] and row["source"] not in seen:
                summary["distinct"] += int(novel)
        check(hinted == row["hints"].keys(), "unused hints")
        counts["programs"] += len(table)
        if not row["passing"]:
            seen.add(row["source"])
            counts["failed"] += 1
    counts["distinct"] = len(seen)
    return counts, by_method


def report(fit, rows, live):
    counts, results = verify(fit, rows, live)
    print(
        "Trials",
        len(rows),
        "failed",
        counts["failed"],
        "distinct failed",
        counts["distinct"],
        "programs",
        counts["programs"],
    )
    print(
        "Training",
        fit["distinct"],
        fit["cost"],
        "setup",
        sum((cost(r["setup"]) for r in rows if r["setup"]), collections.Counter()),
    )
    print("Method New Miss Exact Unique First Reject Queries Programs CPU Wall")
    for m, r in results.items():
        print(
            m,
            *(
                round(r[k], 3)
                for k in (
                    "new",
                    "miss",
                    "exact",
                    "distinct",
                    "first",
                    "rejected",
                    "queries",
                    "programs",
                    "cpu",
                    "wall",
                )
            ),
        )
    for site in SITES:
        group = [r for r in rows if r["name"] == site and not r["passing"]]
        print(
            site,
            len(group),
            *(
                sum(r["methods"][m]["novel"] for r in group)
                for m in ("adaptive", "paired", "kept", "learned", "scalar", "binary", "distance")
            ),
        )
    for a, b in [
        ("distance", "adaptive"),
        ("distance", "paired"),
        ("distance", "binary"),
        ("distance", "scalar"),
        ("learned", "direct"),
        ("learned", "kept"),
    ]:
        deltas = [r["methods"][a]["novel"] - r["methods"][b]["novel"] for r in rows]
        print(a, b, "gain", deltas.count(1), "loss", deltas.count(-1))


def unpack(folder):
    fit = json.loads((folder / "training.json").read_bytes())
    rows = [
        json.loads(line)
        for site in SITES
        for line in (folder / (site + ".jsonl")).read_bytes().splitlines()
    ]
    return fit, rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Regenerate programs and run checks.")
    parser.add_argument("--pack", type=Path)
    parser.add_argument("--file", type=Path, default=FILE)
    args = parser.parse_args()
    if args.pack:
        fit, rows = unpack(args.pack)
    else:
        fit, rows = json.loads(gzip.decompress(args.file.read_bytes()))
    report(fit, rows, args.live)
    if args.pack:
        raw = json.dumps(
            [fit, rows], ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode()
        with args.file.open("xb") as f:
            f.write(gzip.compress(raw, mtime=0))
        check(gzip.decompress(args.file.read_bytes()) == raw, "readback")


if __name__ == "__main__":
    main()
