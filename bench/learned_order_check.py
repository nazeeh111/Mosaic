"""Offline accounting, plus independent reconstruction by changed line for the sealed search."""

from __future__ import annotations

import argparse
import gzip
import itertools
import json
import operator
import re
import time
from collections import Counter, defaultdict
from functools import reduce
from pathlib import Path

from .evidence import require, sha
from .verify_experience import PRIVATE, PUBLIC, regenerate, score

TEACHERS = (
    "calendar",
    "help",
    "ranges",
    "size",
    "windows",
    "batches",
    "easter",
    "range_valid",
    "truncate",
    "rgb",
    "hsv",
    "yiq",
)
PANEL = (
    "jellyfish",
    "qrcode",
    "convertdate",
    "geographiclib",
    "rich",
    "xlsxwriter",
    "period",
    "scale",
    "python_bidi",
)
PRIOR = ("best", "frequency", "votes")
CUSTOM = ("ordinal", "current", "boolean", "boolean-votes", *PRIOR)
METHODS = (
    "select",
    "whole",
    "consensus",
    "greedy",
    "random",
    "evolve",
    "additive",
    "paired",
    "frozen",
    "adaptive",
    "distance",
    *CUSTOM,
)


def load(path):
    record = json.loads(gzip.decompress(path.read_bytes()))
    require(record.pop("digest") == sha(record), "invalid evidence digest")
    return record


def clock():
    return time.monotonic(), time.process_time()


def elapsed(begin):
    return dict(
        zip(("wall", "cpu"), [b - a for a, b in zip(begin, clock(), strict=True)], strict=True)
    )


def price(row):
    require(
        set(row) == {"cpu", "wall"}
        and all(type(v) in (int, float) and 0 <= v < 1e8 for v in row.values()),
        "invalid clock",
    )
    return Counter(row)


def bitset(bits):
    return [1 << j for j in range(bits)]


def tally(items, method):
    """Count check changes from both ends instead of using the searcher's voting function."""
    unique = set()
    totals = defaultdict(Counter)
    for item in items:
        rows = dict(item["rows"])
        if PUBLIC in rows.values() or item["source"] in unique:
            continue
        unique.add(item["source"])
        best = min(rows, key=lambda m: (-rows[m].bit_count(), m.bit_count(), m))
        for i, key in enumerate(item["keys"]):
            if not key:
                continue
            line, sign, hashes = key
            bit = 1 << i
            if method == "frequency":
                net = -1
            elif method == "best":
                net = 1 if best & bit else -1
            else:
                net = sum(
                    q.bit_count() - rows[m ^ bit].bit_count()
                    for m, q in rows.items()
                    if m & bit and m ^ bit in rows
                )
            if net:
                for h in hashes:
                    totals[h][(item["name"], line)] += sign if net > 0 else -sign
    return {
        h: [
            sum(1 if n > 0 else -1 for n in votes.values() if n),
            sum(v != 0 for v in votes.values()),
        ]
        for h, votes in totals.items()
    }


def identify(old, new):
    """Recover changed tokens by common prefix and suffix, independently of the diff."""
    changed = [
        (i, x, y)
        for i, (x, y) in enumerate(zip(old.splitlines(), new.splitlines(), strict=True))
        if x != y
    ]
    ((line, x, y),) = changed
    left, right = [re.findall(r"\w+|[ \t]+|[^\w \t]", s) for s in (x, y)]
    edge = next(i for i, (a, b) in enumerate(zip(left, right)) if a != b)
    n = 0
    while n + edge < min(len(left), len(right)) and left[-1 - n] == right[-1 - n]:
        n += 1
    a, b = ["".join(p[edge : len(p) - n]) for p in (left, right)]
    if not a or not b or max(len(a), len(b)) > 16:
        return None
    prefix = [t for t in left[:edge] if t.strip()]
    suffix = [t for t in left[len(left) - n :] if t.strip()]

    def shape(v):
        return "id" if v.isidentifier() else "num" if v.isdecimal() else v

    l = shape(prefix[-1]) if prefix else ""
    r = shape(suffix[0]) if suffix else ""
    role = prefix[0] if prefix and prefix[0] in ("if", "else", "return", "elif", "for") else "other"
    tags = [[], ["left", l], ["right", r], ["both", l, r], ["role", role]]
    return [line, 1 if b < a else -1, [sha([sorted([a, b]), *tag]) for tag in tags]]


def reconstruct(k, row):
    base, originals, render, _ = regenerate(k, row["seed"])
    require(sha(base) == row["source"], "source changed")
    n = max(originals).bit_length()
    require(
        row["keys"] == [identify(base, render(b)) for b in bitset(n)], "changed token signatures"
    )
    return list(dict.fromkeys([0, *originals])), render


def training(record, live):
    rows = record["rows"]
    require(
        [(r["name"], r["seed"]) for r in rows]
        == list(itertools.product(TEACHERS, range(51800, 51824))),
        "training population",
    )
    last = None
    for row in rows:
        price(row["time"])
        require(
            len(row["rows"]) == len(dict(row["rows"]))
            and all(0 <= m < (1 << len(row["keys"])) and 0 <= v <= PUBLIC for m, v in row["rows"]),
            "training masks",
        )
        if live:
            if row["name"] != last:
                from .kernels import Kernel

                k = Kernel(row["name"])
                last = row["name"]
            masks, render = reconstruct(k, row)
            require(row["rows"] == [[m, k.measure(render(m))] for m in masks], "training labels")
    require(set(record["priors"]) == set(PRIOR), "priors")
    for method, rec in record["priors"].items():
        require(tally(rows, method) == rec["book"], "incorrect learned counts")
        price(rec["time"])


def choice(observed, hints, labels, method, book):
    """Rebuild each custom nomination from the public prefix."""
    order = sorted(
        observed,
        key=lambda m: (-observed[m].bit_count(), sum(hints[m]) if hints else 0, m.bit_count(), m),
    )
    utility = {}
    for b, key in zip(bitset(len(labels)), labels, strict=True):
        gain = loss = up = down = off = on = 0
        for m, v in observed.items():
            if m & b:
                on |= v
                if m ^ b in observed:
                    base = observed[m ^ b]
                    gain += (v & ~base).bit_count()
                    loss += (base & ~v).bit_count()
                    if hints:
                        for new, old in zip(hints[m], hints[m ^ b], strict=True):
                            up += new < old
                            down += new > old
            else:
                off |= v
        unique = (on.bit_count() - off.bit_count()) / max(1, (on ^ off).bit_count())
        bonus = 0
        if key:
            _, orientation, tags = key
            for tag in tags:
                n, d = book.get(tag, [0, 0])
                bonus += orientation * n / (d + 2)
            bonus = 2 * bonus / len(tags)
        if method == "ordinal":
            bonus = unique
        net = (gain - loss) / max(1, gain + loss) + (up - down) / max(1, up + down)
        utility[b] = round(100000 * (net + unique + bonus))
    root = order[0]

    def value(m):
        return (
            sum(q for b, q in utility.items() if m & b),
            -(m ^ root).bit_count(),
            -m.bit_count(),
            -m,
        )

    if method != "ordinal":
        optimum = sum(b for b, v in utility.items() if v > 0 or v == 0 and root & b)
        if optimum not in observed:
            return optimum
        batch = {m ^ b for m in order[:5] for b in utility} - observed.keys()
        if batch:
            return max(batch, key=value)
    for parent in order[:16]:
        batch = {parent ^ b for b in utility} - observed.keys()
        if batch:
            return max(batch, key=lambda m: (value(m)[0], -m.bit_count(), -m))
    return None


def check_row(row, books):
    require(row["status"] == "searched" and set(row["methods"]) == set(METHODS), "missing search")
    initial = row["methods"]["select"]["trace"]
    masks = list(dict.fromkeys([0, *itertools.chain.from_iterable(row["runs"])]))
    require(
        len(row["runs"]) == 4 and [m for m, _ in initial] == masks and initial[0][1] != PUBLIC,
        "worker pool",
    )
    values = {}
    used = set()
    for name, record in row["methods"].items():
        history = {}
        trace = record["trace"]
        require(
            trace[: len(initial)] == initial and len(trace) - len(initial) <= 8,
            "changed pool or budget",
        )
        for i, (m, v) in enumerate(trace):
            require(
                type(m) is int
                and 0 <= m < 1 << len(row["keys"])
                and m not in history
                and type(v) is int
                and 0 <= v <= PUBLIC
                and values.setdefault(m, v) == v,
                "invalid public check",
            )
            if i >= len(initial):
                require(PUBLIC not in history.values(), "continued after a public pass")
                if name in CUSTOM:
                    vectors = (
                        {q: row["hints"][str(q)] for q in history}
                        if not name.startswith("boolean")
                        else {}
                    )
                    prior = "votes" if name == "boolean-votes" else name
                    expected = choice(history, vectors, row["keys"], name, books.get(prior, {}))
                    require(expected == m, "changed nomination")
            history[m] = v
            if name == "distance" or name in CUSTOM and not name.startswith("boolean"):
                used.add(str(m))
        result = next((m for m, v in trace if v == PUBLIC), None)
        require(
            record["answer"] == result and (record["hash"] is None) == (result is None),
            "wrong selection",
        )
        if name in CUSTOM and result is None and len(trace) - len(initial) < 8:
            vectors = (
                {q: row["hints"][str(q)] for q in history} if not name.startswith("boolean") else {}
            )
            prior = "votes" if name == "boolean-votes" else name
            require(
                choice(history, vectors, row["keys"], name, books.get(prior, {})) is None,
                "early stop",
            )
        price(record["search"])
    require(set(row["hints"]) == used, "unaccounted distances")
    for mask, vector in row["hints"].items():
        require(
            len(vector) == 48
            and all(
                type(d) is int and 0 <= d <= 10000 and (not d or not values[int(mask)] & (1 << i))
                for i, d in enumerate(vector)
            ),
            "invalid distance",
        )
    return values


def grade_one(k, row, values):
    from .distance_study import observed

    begin = clock()
    masks, render = reconstruct(k, row)
    require(masks == list(dict(row["methods"]["select"]["trace"])), "worker replay")
    for m, verdict in values.items():
        text = render(m)
        if str(m) in row["hints"]:
            require(observed(k, text)["distance"] == row["hints"][str(m)], "different distance")
        require(score(text, k)[0] == verdict, "inconsistent public replay")
    audit = elapsed(begin)
    begin = clock()
    require(score(k.text, k) == (PUBLIC, True), "reference control")
    passing = [m for m in masks if score(render(m), k)[1]]
    controls = elapsed(begin)
    methods = {}
    for name, record in row["methods"].items():
        begin = clock()
        m = record["answer"]
        if m is None:
            m, v = min(
                record["trace"],
                key=lambda item: (-item[1].bit_count(), item[0].bit_count(), item[0]),
            )
            require(v == score(render(m), k)[0], "witness replay")
            result = {"witness": [m, v]}
        else:
            text = render(m)
            require(sha(text) == record["hash"], "answer hash")
            grades = [score(text, k) for _ in range(2)]
            require(grades[0] == grades[1] and grades[0][0] == PUBLIC, "candidate reconstruction")
            hidden = [k.measure(text, private=True) for _ in range(2)]
            require(
                hidden[0] == hidden[1] and (hidden[0] == PRIVATE) == grades[0][1],
                "hidden acceptance",
            )
            result = {"hidden": hidden}
        methods[name] = {**result, "time": elapsed(begin)}
    return {
        "name": k.name,
        "seed": row["seed"],
        "passing": passing,
        "reference": sha(k.text),
        "audit": audit,
        "controls": controls,
        "methods": methods,
    }


def panel(record, grade=False):
    require(record["model_calls"] == record["inference_usd"] == 0, "inference")
    training(record["training"], grade)
    books = {m: info["book"] for m, info in record["training"]["priors"].items()}
    seen = {row["source"] for row in record["training"]["rows"]}
    require([group["name"] for group in record["cases"]] == list(PANEL), "transfer population")
    output = []
    for group in record["cases"]:
        n = group["name"]
        price(group["setup"])
        if grade:
            from .learned_order_inputs import Transfer

            k = Transfer(n, grade=True)
            require(len(k.sites) == group["sites"], "site count")
        schedule = list(range(92800, 92824)) if group["sites"] >= 4 else []
        require([row["seed"] for row in group["jobs"]] == schedule, "missing search")
        for row in group["jobs"]:
            require(row["name"] == n and row["source"] not in seen, "training overlap")
            price(row["generation"])
            if row["status"] == "passing-base":
                if grade:
                    require(k.measure(k.broken(row["seed"])) == PUBLIC, "wrong passing base")
                continue
            values = check_row(row, books)
            if grade:
                output.append(grade_one(k, row, values))
        if grade:
            print(n, "rechecked", len(group["jobs"]), flush=True)
    return output


def contributors(runs, answer):
    supply = [reduce(operator.or_, path, 0) for path in runs]
    for size in range(1, len(runs) + 1):
        if any(
            reduce(operator.or_, group) & answer == answer
            for group in itertools.combinations(supply, size)
        ):
            return size
    raise ValueError("unknown edit")


def summary(public, grade):
    require(sha(public) == grade["public"], "different public decisions")
    history = public["training"]
    training_cost = sum((price(row["time"]) for row in history["rows"]), Counter())
    unique = {row["source"] for row in history["rows"] if PUBLIC not in dict(row["rows"]).values()}
    totals = {m: Counter() for m in METHODS}
    facts = Counter()
    for name in [*PRIOR, "boolean-votes"]:
        totals[name].update(training_cost)
        totals[name].update(
            price(history["priors"]["votes" if name == "boolean-votes" else name]["time"])
        )
    billed = sum((price(group["setup"]) for group in public["cases"]), Counter())
    tasks = defaultdict(Counter)
    failures = set()
    recovered = defaultdict(set)
    grades = iter(grade["rows"])
    distinct = set()
    for group in public["cases"]:
        for row in group["jobs"]:
            name, seed = row["name"], row["seed"]
            billed.update(price(row["generation"]))
            facts["draws"] += 1
            if row["status"] == "passing-base":
                facts["passing_base"] += 1
                continue
            g = next(grades)
            require(
                (g["name"], g["seed"]) == (name, seed) and set(g["methods"]) == set(METHODS),
                "different grade roster",
            )
            price(g["audit"])
            billed.update(price(g["controls"]))
            initial = row["methods"]["select"]["trace"]
            selected = any(v == PUBLIC for _, v in initial)
            if selected:
                facts["passing_input"] += 1
                facts["passing_input_private"] += bool(g["passing"])
            else:
                require(not g["passing"], "an individual already passed")
                failures.add((name, seed))
                tasks[name]["failed"] += 1
                facts["originals"] += len(initial) - 1
            first = row["source"] not in distinct and not selected
            if first:
                distinct.add(row["source"])
            for method, out in totals.items():
                run = row["methods"][method]
                test = g["methods"][method]
                out.update(price(run["search"]))
                out.update(price(test["time"]))
                trials = len(run["trace"]) - len(initial)
                out["extra"] += trials
                if run["answer"] is None:
                    nearest = min(
                        run["trace"],
                        key=lambda pair: (-pair[1].bit_count(), pair[0].bit_count(), pair[0]),
                    )
                    require(sha(test["witness"]) == sha(nearest), "incorrect witness")
                    out["miss"] += 1
                    continue
                a, b = test["hidden"]
                require(
                    type(a) is int and type(b) is int and 0 <= a == b <= PRIVATE, "hidden repeat"
                )
                exact = run["hash"] == g["reference"]
                require(not exact or a == PRIVATE, "positive rejected")
                if selected:
                    continue
                if a != PRIVATE:
                    out["rejected"] += 1
                    continue
                out["new"] += 1
                out["exact"] += exact
                out["first"] += trials == 1
                out["distinct"] += first
                out["multi"] += contributors(row["runs"], run["answer"]) > 1
                tasks[name][method] += 1
                recovered[method].add((name, seed))
    require(next(grades, None) is None, "surplus grade")
    for name, out in totals.items():
        out.update(billed)
        out["gain"] = len(recovered["votes"] - recovered[name])
        out["loss"] = len(recovered[name] - recovered["votes"])
        require(
            out["new"] + out["miss"] + out["rejected"] == len(failures), "incorrect denominator"
        )
    return {
        "observations": facts,
        "distinct_failed": len(distinct),
        "training_sources": len(unique),
        "training": training_cost,
        "common": billed,
        "verification": price(grade["time"]),
        "methods": totals,
        "by_function": tasks,
    }


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("public", type=Path)
    args.add_argument("--grade", type=Path)
    args.add_argument("--check", type=Path)
    params = args.parse_args()
    public = load(params.public)
    begin = clock()
    require(not (params.grade and params.check), "choose one grading mode")
    result = panel(public, bool(params.grade))
    if params.check:
        print(json.dumps(summary(public, load(params.check)), indent=2))
    if params.grade:
        payload = {"public": sha(public), "rows": result, "time": elapsed(begin)}
        print(json.dumps(summary(public, payload), indent=2))
        with params.grade.open("xb") as stream:
            stream.write(
                gzip.compress(
                    json.dumps({**payload, "digest": sha(payload)}, sort_keys=True).encode(),
                    mtime=0,
                )
            )
    print("Verified", elapsed(begin))
