"""Replay the comparison independently of the Mosaic planner and its edit parser."""

from __future__ import annotations

import argparse
import collections
import gzip
import hashlib
import json
import math
from pathlib import Path

SITES = ("size", "windows", "batches", "easter", "range_valid", "truncate", "rgb", "hsv", "yiq")
ARMS = (
    "select",
    "whole",
    "consensus",
    "additive",
    "greedy",
    "evolve",
    "paired",
    "adaptive",
    "majority",
    "experience",
)
PUBLIC = (1 << 48) - 1
PRIVATE = (1 << 64) - 1
PUBLISHED = Path(__file__).parent / "results/experience.jsonl.gz"


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(value):
    encoded = json.dumps(
        value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    )
    return hashlib.sha256(encoded.encode()).hexdigest()


def score(text, kernel):
    # Compile only lines independently reconstructed from the pinned
    # generator. The supplied record never supplies executable bytes.
    env = kernel.env.copy()
    exec(compile(text, "reconstructed.py", "exec"), env)  # noqa: S102
    fn = env[kernel.fn]

    def run(cases):
        passed = 0
        for i, (args, wanted) in enumerate(cases):
            try:
                actual = fn(*args)
                if isinstance(actual, collections.abc.Iterator):
                    actual = tuple(actual)
                outcome = ("value", actual)
            except (
                ArithmeticError,
                TypeError,
                IndexError,
                ValueError,
                KeyError,
                AttributeError,
            ) as exc:
                outcome = ("error", type(exc).__name__)
            if outcome == wanted:
                passed += 1 << i
        return passed

    public = run(kernel.public)
    return public, public == PUBLIC and run(kernel.private) == PRIVATE


def regenerate(kernel, seed):
    # Reuse only the controlled worker and test generator. Reconstruct
    # edits as entire changed lines independently of token alignment.
    from .kernels import walk

    base = kernel.broken(seed)
    sources = list(
        dict.fromkeys(
            t for i in range(4) for t in walk(base, kernel.sites, i, seed, kernel.measure)
        )
    )
    lines = base.splitlines(keepends=True)
    alternatives = {}
    for text in sources:
        for i, (old, new) in enumerate(zip(lines, text.splitlines(keepends=True), strict=True)):
            if old != new:
                check(alternatives.setdefault(i, new) == new, "non-binary choice")
    locations = sorted(alternatives)

    def render(m):
        check(type(m) is int and 0 <= m < 1 << len(locations), "invalid mask")
        new = lines.copy()
        for j, i in enumerate(locations):
            if m & (1 << j):
                new[i] = alternatives[i]
        return "".join(new)

    originals = []
    for text in sources:
        current = text.splitlines(keepends=True)
        mask = sum(1 << j for j, i in enumerate(locations) if current[i] != lines[i])
        check(render(mask) == text, "worker reconstruction")
        originals.append(mask)
    choices = {}
    counts = collections.Counter(base.split("\n"))
    for j, i in enumerate(locations):
        a = lines[i].removesuffix("\n")
        b = alternatives[i].removesuffix("\n")
        if counts[a] == 1 and not counts[b]:
            choices[1 << j] = (
                sha(["line-pair-v1", "unit.py", *sorted([a, b])]),
                1 if a < b else -1,
            )
    return base, originals, render, choices


def votes(choices, rows):
    result = {}
    data = dict(rows)
    for bit, (key, direction) in choices.items():
        evidence = {}
        for i, (mask, p) in enumerate(rows):
            if mask & bit or mask + bit not in data:
                continue
            q = data[mask + bit]
            if p == q or p | q not in (p, q):
                continue
            j = next(j for j, (m, _) in enumerate(rows) if m == mask + bit)
            sign = direction if q > p else -direction
            evidence.setdefault(sign, [sign, i, j])
        if len(evidence) == 1:
            result[key] = next(iter(evidence.values()))
    return result


def verify(rows, run=True, names=SITES):
    check(len({d["identity"] for d in rows}) == 1, "mixed versions")
    check(
        [(d["kernel"], d["seed"]) for d in rows]
        == [(n, s) for n in names for s in range(20100, 20124)],
        "incomplete or unordered study",
    )
    for name in names:
        memory = {}
        cache = {}
        if run:
            from .kernels import Kernel

            k = Kernel(name)
            check(score(k.text, k) == (PUBLIC, True), "positive control")
        for row in (d for d in rows if d["kernel"] == name):
            check(
                sha({a: b for a, b in row.items() if a != "record"}) == row["record"], "row changed"
            )
            check(
                row["workers"] == 4
                and row["actions"]
                == (4 * (1 + min(5, len(k.sites))) if run else (20 if name == "truncate" else 24))
                and row["model_calls"] == row["inference_usd"] == 0,
                "worker cost",
            )
            key = row["source"]
            prior = [s for s in memory if s != key]
            check(row["prior"] == prior, "future or duplicate training data")
            pool = list(dict.fromkeys([0, *row["original"]]))
            initial = row["decisions"]["select"]["trace"]
            check(
                [m for m, v in initial] == pool and len(row["original"]) == row["inputs"],
                "initial pool",
            )
            if run:
                base, originals, render, choices = regenerate(k, row["seed"])
                check(
                    row["task"] == sha([name, base]) and key == sha({"unit.py": base}),
                    "wrong source",
                )
                check(originals == row["original"], "worker mismatch")
                for data in row["decisions"].values():
                    for m, v in data["trace"]:
                        text = render(m)
                        if text not in cache:
                            cache[text] = score(text, k)
                        check(cache[text][0] == v, "public verdict")
                check(cache[base][0] != PUBLIC, "negative control")
                check(
                    [sha(render(m)) for m in originals if cache[render(m)][1]] == row["passing"],
                    "passing originals",
                )
                tally = collections.Counter()
                for src in prior:
                    for sig, (sign, _, _) in memory[src]["votes"].items():
                        tally[sig] += sign
                check(
                    row["decisions"]["experience"]["matches"]
                    == sum(tally[sig] != 0 for sig, _ in choices.values()),
                    "incorrect history",
                )
            check(set(row["decisions"]) == set(ARMS), "missing strategy")
            for a, d in row["decisions"].items():
                trace = d["trace"]
                extra = len(trace) - len(initial)
                check(
                    trace[: len(initial)] == initial
                    and 0 <= extra <= 8
                    and len(dict(trace)) == len(trace),
                    "changed input, duplicate or budget",
                )
                check(
                    0 <= d["guided"] <= min(extra, 4)
                    and (
                        not d["guided"]
                        or (prior and d["matches"] and a in {"experience", "majority"})
                    ),
                    "guidance",
                )
                good = [m for m, v in trace if v == PUBLIC]
                winner = good[0] if good else None
                check(
                    d["answer"] == winner and d["first"] == (extra if good else None), "first hit"
                )
                check(not good or not extra or trace[-1][0] == winner, "search after passing")
                check(
                    d["novel"] == (d["passed"] and not row["passing"] and winner not in pool),
                    "novelty",
                )
                if run:
                    text = render(winner) if good else None
                    check(
                        d["hash"] == (sha(text) if good else None)
                        and d["exact"] == (text == k.text),
                        "output identity",
                    )
                    check(
                        d["passed"] == (text is not None and cache[text][1]), "independent outcome"
                    )
                for clock in [
                    row["generation"],
                    row["controls"],
                    row["learning"],
                    d["search"],
                    d["gate"],
                ]:
                    check(
                        all(math.isfinite(clock[t]) and clock[t] >= 0 for t in ("wall", "cpu")),
                        "invalid cost",
                    )
            record = row["added"]
            check(
                (record is not None)
                == (key not in memory and all(v != PUBLIC for m, v in initial)),
                "improper training source",
            )
            if record is not None:
                check(
                    record["source"] == key
                    and record["task"] == row["task"]
                    and record["digest"] == sha({a: b for a, b in record.items() if a != "digest"}),
                    "bad teaching record",
                )
                if run:
                    check(record["votes"] == votes(choices, initial), "bad comparison")
                    trace = [
                        {
                            "mask": m,
                            "passed": v,
                            "tree": sha({"unit.py": render(m)}),
                            "role": "input" if m else "base",
                            "decision": {},
                        }
                        for m, v in initial
                    ]
                    check(record["report"] == sha(trace), "unknown teacher trace")
                memory[key] = record
        if run:
            print(name, len(cache), "programs independently checked", flush=True)


def totals(rows, arm):
    counts = collections.Counter()
    for r in rows:
        d = r["decisions"][arm]
        baseline = r["decisions"]["adaptive"]
        n = len(d["trace"])
        counts.update(
            {
                "new": d["novel"],
                "exact_new": d["novel"] and d["exact"],
                "first": d["novel"] and d["first"] == 1,
                "picked": d["passed"] and not d["novel"],
                "miss": d["answer"] is None,
                "rejected": d["answer"] is not None and not d["passed"],
                "wins": d["novel"] and not baseline["novel"],
                "losses": baseline["novel"] and not d["novel"],
                "proposals": n - len(r["decisions"]["select"]["trace"]),
                "measurements": n,
                "guided": d["guided"],
                "matched": bool(d["matches"]),
            }
        )
        parts = [r["generation"], r["controls"], d["search"], d["gate"]]
        if arm == "experience":
            parts.append(r["learning"])
        for t in ("cpu", "wall"):
            counts[t] += sum(part[t] for part in parts)
    return dict(counts)


def summarize(rows):
    failed = [r for r in rows if not r["passing"]]
    print(
        len(rows),
        "episodes",
        len({r["source"] for r in rows}),
        "sources",
        len(failed),
        "failed pools",
        len({r["source"] for r in failed}),
        "failed sources",
    )
    print(
        "lessons",
        sum(bool(r["added"]) for r in rows),
        "votes",
        sum(len((r["added"] or {}).get("votes", {})) for r in rows),
    )
    for n in dict.fromkeys(r["kernel"] for r in rows):
        group = [r for r in failed if r["kernel"] == n]
        print(
            n,
            len(group),
            *(
                totals(group, a).get("new", 0)
                for a in ["adaptive", "paired", "majority", "experience"]
            ),
        )
    for arm in ARMS:
        print(arm, totals(rows, arm))
    for kind, dataset in [
        ("cold", [r for r in failed if not r["prior"]]),
        ("prior", [r for r in failed if r["prior"]]),
        ("unique", list({r["source"]: r for r in reversed(failed)}.values())),
    ]:
        print(
            kind,
            len(dataset),
            [totals(dataset, a).get("new", 0) for a in ("adaptive", "majority", "experience")],
        )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--pack", type=Path, help="verify a run directory before packing the raw records"
    )
    p.add_argument("--file", type=Path, default=PUBLISHED)
    p.add_argument(
        "--summary", action="store_true", help="offline arithmetic and consistency checks only"
    )
    args = p.parse_args()
    if args.pack:
        if args.summary:
            p.error("packing requires full verification")
        raw = b"".join((args.pack / (name + ".jsonl")).read_bytes() for name in SITES)
    else:
        raw = gzip.decompress(args.file.read_bytes())
    rows = [json.loads(line) for line in raw.splitlines()]
    verify(rows, not args.summary)
    if args.pack:
        with args.file.open("xb") as stream:
            stream.write(gzip.compress(raw, mtime=0))
        check(gzip.decompress(args.file.read_bytes()) == raw, "receipt changed")
    summarize(rows)


if __name__ == "__main__":
    main()
