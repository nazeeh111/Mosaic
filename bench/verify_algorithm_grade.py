"""Recount the comparison of candidate programs without executing archived code."""

from __future__ import annotations

import gzip
import hashlib
import json
import math
from collections import Counter
from pathlib import Path

ARMS = ("mosaic", "boundary", "random", "literal")
HERE = Path(__file__).resolve().parent / "results/challenge"
PUBLIC = "af553cafdb76029f4b1dda8d401430b092a352ee821f1f71270f4002243aa7cc"
GRADE = "e55e4a5bfb14037df39affb0d7043c637251318c5fe28d34edd754d5e33c9ab7"
DEVELOPMENT = "2f324fa8a471ed4d9d04290397b52bf21b178ee3dbbfdcd8256476d51f7058ca"


def require(ok, why):
    if not ok:
        raise ValueError(why)


def seconds(pair):
    require(
        set(pair) == {"wall", "cpu"}
        and all(type(x) in (int, float) and math.isfinite(x) and x >= 0 for x in pair.values()),
        "invalid time",
    )
    return Counter(pair)


def original(case):
    n = case["count"]
    positive, negative = case["passes"], case["fails"]
    omit = case["omit"]
    require(
        type(n) is int and 0 < n <= 128 and len(positive) == len(negative) == 2, "original examples"
    )
    all_bits = (1 << n) - 1
    require(
        all(type(x) is int and 0 <= x <= all_bits for x in [*positive, *negative, omit]),
        "original mask",
    )
    unmeasured = []
    for p, q in zip(positive, negative, strict=True):
        require(not (p & q or (p | q) & omit), "contradictory original verdict")
        unmeasured.append(all_bits ^ (p | q | omit))
    uncertainty = case["uncertain"]
    require(
        all(type(x) is int and x >= 0 for x in uncertainty.values())
        and sum(uncertainty.values()) == sum(x.bit_count() for x in unmeasured),
        "unknown accounting",
    )
    unknown = (unmeasured[0] | unmeasured[1]).bit_count()
    shared = positive[0] & positive[1]
    separates = negative[0] & positive[1]
    return Counter(
        examples=n,
        skips=omit.bit_count(),
        unknown=unknown,
        weak=int(bool(shared and separates and not negative[1])),
        fixed_failures=negative[1].bit_count(),
    )


def decision(row):
    question = row["status"] != "no-offer"
    require(row["rechecks"] == 4 * question, "missing isolated replays")
    if not question:
        require("oracle" not in row and "choices" not in row, "spurious score")
        return (False, False, False)
    pair = row["choices"]
    require(
        len(set(pair)) == len(pair) == 2 and row["repeated"] == pair + pair[::-1], "unstable answer"
    )
    require(row["ordinary"] in (1, 2) and row["size"] > 0, "unsupported observation")
    if row["status"] == "replay-mismatch":
        require(row["encoding"] == "mapping" and row["domain"] is False, "unexpected correction")
    else:
        require(
            row["status"] == ("distinct" if row["domain"] else "invalid-domain"), "domain status"
        )
    if not row["domain"]:
        require(row["oracle"] is None, "invalid input scored")
        return (True, False, False)
    labels = row["oracle"]
    require(len(labels) == 2 and all(type(x) is bool or x is None for x in labels), "specification")
    return (True, True, labels == [False, True])


def verify(archive, packet):
    require(
        hashlib.sha256(archive).hexdigest() == packet["public"] == PUBLIC, "first decision seal"
    )
    first = json.loads(archive)
    keys = [r["key"] for r in packet["rows"]]
    require(len(keys) == 40 and keys == sorted(set(keys)), "roster")
    status, native, skipped, measured = (Counter() for _ in range(4))
    panels = {k: {m: Counter() for m in ARMS} for k in ("eligible", "shared", "complete")}
    costs = {k: Counter() for k in ("first", "controls", "confirmation", "original")}
    for i, r in enumerate(packet["rows"]):
        if "skip" in r:
            require(str(i) not in first["records"] and "arms" not in r, "removed decision")
            skipped[r["skip"]] += 1
            continue
        require(
            first["records"][str(i)] == r["decision"] and set(r["arms"]) == set(ARMS),
            "decision binding",
        )
        status[r["state"]] += 1
        observed = original(r["native"])
        native += observed
        costs["original"] += seconds(r["native"]["seconds"])
        groups = ["eligible"]
        if observed["weak"]:
            groups.append("shared")
            if not observed["unknown"]:
                groups.append("complete")
        accepted = {}
        for arm, item in r["arms"].items():
            offered, valid, hit = decision(item)
            accepted[arm] = hit
            n = item["queries"]
            require(type(n) is int and 0 <= n <= 128, "query budget")
            count = n * 4
            if arm == "mosaic":
                require(
                    n == r["observations"]["attempted"] and offered == (r["state"] == "difference"),
                    "wrong recommendation",
                )
                count += 4 * int(offered and n > 1)
            require(item["calls"] == count, "execution count")
            costs["first" if arm == "mosaic" else "controls"] += seconds(item["cost"])
            costs["confirmation"] += seconds(item["confirmation"])
            for group in groups:
                target = panels[group][arm]
                target.update(
                    cases=1,
                    offered=offered,
                    valid=valid,
                    supported=hit,
                    calls=count,
                    rechecks=item["rechecks"],
                    queries=n,
                    processes=item["processes"],
                )
                target.update(seconds(item["cost"]))
        for arm in ARMS:
            for group in groups:
                panels[group][arm].update(
                    mosaic_only=accepted["mosaic"] and not accepted[arm],
                    other_only=accepted[arm] and not accepted["mosaic"],
                )
    require(
        skipped == {"custom": 9, "generator": 2}
        and status == first["summary"]
        and sum(status.values()) == len(first["records"]) == 29,
        "missing pair",
    )
    require(packet["times"]["first"] == first["time"], "first run costs")
    commands = packet["commands"]
    require(
        set(commands) == {"setup", "primary", "baseline", "confirm", "original", "original-2"},
        "missing attempt",
    )
    for k, cmd in (
        ("setup", "setup"),
        ("first", "primary"),
        ("controls", "baseline"),
        ("confirmation", "confirm"),
        ("original", "original-2"),
    ):
        require(
            costs.get(k, Counter()) <= seconds(packet["times"][k]) <= seconds(commands[cmd]),
            "unaccounted work",
        )
    for c in commands.values():
        measured += seconds(c)
    return {
        "excluded": skipped,
        "automatic": status,
        "original": native,
        "panels": panels,
        "command_seconds": {k: round(v, 2) for k, v in measured.items()},
    }


def development(packet, rerun):
    """Keep the post-disclosure replay separate from the first comparison."""
    original_rows = [r for r in packet["rows"] if "arms" in r]
    summary = Counter()
    stages = rerun["commands"]
    require(set(stages) == {"search", "algorithms", "algorithms2"}, "missing rerun stage")
    for old, row in zip(original_rows, rerun["rows"], strict=True):
        require(row["key"] == old["key"], "mismatched replay")
        offered, valid, hit = decision(row)
        n = row["queries"]
        require(type(n) is int and 0 < n <= 128, "rerun budget")
        require(row["calls"] == 4 * (n + (offered and n > 1)), "rerun executions")
        shared = original(old["native"])["weak"]
        summary.update(
            cases=1,
            questions=offered,
            valid=valid,
            supported=hit,
            shared=shared,
            shared_supported=shared and hit,
            example_supported=row["example"] and hit,
            calls=row["calls"],
            queries=n,
            replays=row["rechecks"],
        )
    require(
        rerun["summary"]
        == {
            "difference": summary["questions"],
            "no_difference": summary["cases"] - summary["questions"],
        },
        "rerun count",
    )
    for key, stage in [("cost", "search"), ("confirmation", "algorithms2")]:
        measured = sum((seconds(r[key]) for r in rerun["rows"]), Counter())
        require(measured <= seconds(stages[stage]), "rerun time accounting")
    costs = sum(map(seconds, stages.values()), Counter())
    return {**summary, "command_seconds": {k: round(v, 2) for k, v in costs.items()}}


def read(folder=HERE):
    data = (folder / "algorithm-grade.json.gz").read_bytes()
    require(hashlib.sha256(data).hexdigest() == GRADE, "grade seal")
    packet = json.loads(gzip.decompress(data))
    result = verify((folder / "algorithms.json").read_bytes(), packet)
    raw = (folder / "development.json.gz").read_bytes()
    require(hashlib.sha256(raw).hexdigest() == DEVELOPMENT, "development seal")
    result["development"] = development(packet, json.loads(gzip.decompress(raw)))
    return result


if __name__ == "__main__":
    print(json.dumps(read(), indent=2))
