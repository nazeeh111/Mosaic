"""Score the archived teams from the observations, without loading programs or Mosaic."""

from __future__ import annotations

import argparse
import gzip
import itertools
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

from .evidence import read, require, sha

ROOT = Path(__file__).parent
METHODS = (
    "whole",
    "consensus",
    "greedy",
    "evolve",
    "additive",
    "paired",
    "adaptive",
    "propagate",
    "rebase",
    "local",
    "compose",
)
DATA = "e7be580aadd8b1098620b88c770e69afc6e413de3f171fd4cde85da33548a07f"
LABELS = "teams", "failed", "pairs"

# Derived from collective_data.inventory() under the data digest above. Bind
# the task order, examples per split and owners of each admitted function.
# Neither the generated alternatives nor their verdicts enter these pins.
ROSTER = {
    "development": "6aaa0393714962e6dfabf36a05b980d55c34a5234b9791bfca7bf75fadd6d0cb",
    "transfer": "1ae32eb4f666e8576506fac86be7bbd5a4591f3ad518982c40d05763478eca8f",
}
RESERVED_COUNTS = {
    "development": "135dd2485ebbace515b9c81458a324b277296bd93eacf48ebbd3e35c00205096",
    "transfer": "935c891fd749d5799c1e448b261a235aa69f04f073abc654fe54762a08713b07",
}


def load(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def natural(v):
    return type(v) is int and v >= 0


def number(v):
    return type(v) in (int, float) and math.isfinite(v) and v >= 0


def cost(row):
    require(set(row) == {"wall", "cpu"} and all(map(number, row.values())), "clock")
    return Counter(row)


def covers(total, parts):
    # Both the outer clock and each nested clock are rounded to six places.
    return math.fsum(parts) <= total + (len(parts) + 1) * 0.5e-6


def accounting(total, parts):
    original = cost(total)
    used = [cost(part) for part in parts]
    require(all(covers(original[k], [p[k] for p in used]) for k in original), "unaccounted time")


def workers(public):
    """Charge concurrent processes in full and keep calendar time separate."""
    rows = public.get("shards")
    require(rows and rows[0]["offset"] == 0, "start time")
    arms = []
    ends = []
    for row in rows:
        methods = row["methods"]
        require(methods and set(methods) <= set(METHODS), "invalid worker methods")
        arms.extend(methods)
        accounting(row["total"], [row["setup"], *(public["time"][m] for m in methods)])
        require(number(row["offset"]), "start time")
        ends.append(row["offset"] + row["total"]["wall"])
    require(sorted(arms) == sorted(METHODS), "duplicate or missing worker")
    for key, total in (("setup", public["panel"]["setup"]), ("total", public["total"])):
        for unit in ("wall", "cpu"):
            expected = math.fsum(row[key][unit] for row in rows)
            require(abs(total[unit] - expected) <= 1e-6, "worker total")
    elapsed = public.get("elapsed")
    require(number(elapsed) and abs(max(ends) - elapsed) <= 1e-6, "calendar time")


def roster(row):
    keys = row["keys"]
    require(
        all(natural(i) and i < len(keys) for i in [row["base"], *[v[0] for v in row["inputs"]]]),
        "original index",
    )
    return [
        row["id"],
        row["width"],
        keys[row["base"]],
        [[keys[i], owners] for i, owners in row["inputs"]],
    ]


def groups(row, teams):
    keys, values = row["keys"], row["values"]
    require(
        keys == sorted(set(keys)) and all(re.fullmatch("[a-f0-9]{64}", k) for k in keys),
        "program digest",
    )
    require(
        len(values) == len(keys) and natural(row["base"]) and row["base"] < len(keys), "table size"
    )
    require(natural(row["width"]) and row["width"] >= 15, "example count")
    full = (1 << row["width"]) - 1
    passed = {}
    for i, (bits, exceptions, invalid) in enumerate(values):
        require(
            natural(bits)
            and natural(exceptions)
            and (bits | exceptions) <= full
            and not bits & exceptions
            and type(invalid) is bool
            and (not invalid or not bits | exceptions),
            "observation",
        )
        passed[i] = bits
    owners = dict(row["inputs"])
    require(
        len(owners) == len(row["inputs"]) >= 2 and all(natural(i) and i in passed for i in owners),
        "originals",
    )
    models = list(itertools.chain.from_iterable(owners.values()))
    require(
        all(names and names == sorted(names) for names in owners.values())
        and len(models) == len(set(models))
        and set(models) <= set(itertools.chain.from_iterable(teams)),
        "model roster",
    )
    ordered = sorted(owners, key=lambda i: owners[i][0])
    expected = [[i for i in ordered if set(team).intersection(owners[i])] for team in teams]
    expected.append([i for i in ordered if passed[i] != full])
    expected.extend(map(list, itertools.combinations(ordered, 2)))
    require(sha(expected) == sha(row["pools"]), "changed team or screened pair")
    return passed, full


def graded(row, marks, needed, passed):
    if marks is None:
        return set()
    require(
        natural(marks["id"])
        and marks["id"] == row["id"]
        and sha(marks["ids"]) == sha(sorted(needed)),
        "grade population",
    )
    width = row["width"]
    hidden = marks["hidden"]
    require(natural(hidden) and 24 <= hidden <= 128, "private examples")
    full = (1 << (hidden + width)) - 1
    first, repeat = marks["checks"]
    require(first == repeat and len(first) == len(needed), "independent repeats")
    scores = {}
    for item, val, again in zip(sorted(needed), first, repeat, strict=True):
        require(
            natural(val)
            and natural(again)
            and val <= full
            and val & ((1 << width) - 1) == passed[item],
            "public recheck",
        )
        scores[item] = val >> width
    accounting(marks["time"], [marks["reconstruction"]])
    return {k for k, v in scores.items() if v == (1 << hidden) - 1}


def inspect(row, teams, marks):
    passed, full = groups(row, teams)
    root = row["base"]
    needed = {root, *dict(row["inputs"])}
    seen = set(needed)
    groups_ = row["pools"]
    observed = defaultdict(dict)
    require(set(row["plans"]) == set(METHODS), "missing arm")
    for method in METHODS:
        for idx, (pool, plan) in enumerate(zip(groups_, row["plans"][method], strict=True)):
            originals = {root, *pool}
            if any(passed[k] == full for k in originals):
                require(plan == "passing-input", "selection")
                continue
            if len(originals) < 3:
                require(plan == "insufficient", "eligible worker count")
                continue
            require(isinstance(plan, list), "unreported search")
            trials, choice, scope, op, wall = plan
            require(
                len(trials) == len(set(trials)) <= 8 and not originals.intersection(trials),
                "duplicate or excess trial",
            )
            require(
                all(natural(i) and i in passed for i in trials)
                and natural(choice)
                and choice in originals.union(trials)
                and scope in ("enumerated", "observed")
                and number(wall),
                "choice",
            )
            seen.update(trials)
            if op is not None:
                require(isinstance(op, list) and len(op) == 3, "operation format")
                kind, left, right = op
                require(
                    method == "compose"
                    and kind in {"guard", "bound", "normalize"}
                    and natural(left)
                    and natural(right)
                    and left != right
                    and {left, right} <= set(pool) - {root}
                    and choice in trials,
                    "operation origins",
                )
            require(
                not any(passed[k] == full for k in trials[:-1]),
                "search continued after a public pass",
            )
            require(
                passed[choice].bit_count()
                == max(passed[k].bit_count() for k in originals.union(trials)),
                "witness quality",
            )
            if passed[choice] == full:
                require(choice == trials[-1], "wrong public choice")
                needed.add(choice)
            observed[idx][method] = plan
    require(seen == passed.keys(), "unexplained program")
    accepted = graded(row, marks, needed, passed)
    return observed, passed, full, accepted


def verify(public, grade=None):
    meta = public["panel"]
    models = sorted(read(ROOT / "collective.json")["samples"], key=lambda k: sha(["team-v1", k]))
    teams = [models[i::4] for i in range(4)]
    require(
        meta["teams"] == dict(zip("ABCD", teams, strict=True))
        and len(models) == 31
        and meta["data"] == DATA
        and meta["methods"] == list(METHODS)
        and natural(meta["budget"])
        and meta["budget"] == 8,
        "protocol",
    )
    require(
        meta["original_usd"] is None
        and meta["original_seconds"] is None
        and natural(meta["recovery_model_calls"])
        and meta["recovery_model_calls"] == 0,
        "generation accounting",
    )
    require(
        sha(meta["screen"])
        == sha({"development": 20, "transfer": 48, "reference": 77, "inputs": 19}),
        "eligibility",
    )
    require(set(public["time"]) == set(METHODS), "clocks")
    accounting(public["total"], [meta["setup"], *public["time"].values()])
    if "shards" in public or "elapsed" in public:
        workers(public)
    phase = meta["phase"]
    require(
        phase in ROSTER and sha([roster(r) for r in public["cases"]]) == ROSTER[phase],
        "task roster",
    )
    if grade is not None:
        require(
            sha([[r["id"], r["hidden"]] for r in grade["cases"]]) == RESERVED_COUNTS[phase],
            "grade roster",
        )
        accounting(grade["total"], [grade["setup"], *[r["time"] for r in grade["cases"]]])
    table = {label: {m: Counter() for m in METHODS} for label in LABELS}
    solved = {label: {m: set() for m in METHODS} for label in LABELS}
    cases = grade["cases"] if grade is not None else [None] * len(public["cases"])
    for row, marks in zip(public["cases"], cases, strict=True):
        observed, passed, full, accepted = inspect(row, teams, marks)
        owners = dict(row["inputs"])
        for i, pool in enumerate(row["pools"]):
            label = LABELS[0 if i < 4 else 1 if i == 4 else 2]
            for method, out in table[label].items():
                out["groups"] += 1
                if i not in observed:
                    out[row["plans"][method][i]] += 1
                    continue
                trials, k, scope, op, wall = observed[i][method]
                out["eligible"] += 1
                out["trial_seconds"] += wall
                out["trials"] += len(trials)
                out["invalid"] += sum(row["values"][t][2] for t in trials)
                if passed[k] != full:
                    out["miss"] += 1
                    out["exhausted"] += int(scope == "enumerated")
                else:
                    out["proposed"] += 1
                    if marks:
                        if k in accepted:
                            out["accepted"] += 1
                            out["other_archive"] += int(k in owners)
                            out["other_grade"] += int(
                                any(x in accepted and passed[x] == full for x in owners)
                            )
                            out["all_private_failed"] += int(
                                not accepted.intersection([row["base"], *pool])
                            )
                            out["first"] += int(len(trials) == 1)
                            if op:
                                out[op[0]] += 1
                            solved[label][method].add((row["id"], i))
                        else:
                            out["rejected"] += 1
    # Methods run their searches sequentially. Each clock also includes
    # loading the guest and checking the base and all eligible originals.
    for method in METHODS:
        durations = [
            plan[-1]
            for row in public["cases"]
            for plan in row["plans"][method]
            if isinstance(plan, list)
        ]
        require(covers(public["time"][method]["wall"], durations), "trial time exceeds method time")
    for label, methods in table.items():
        for method, v in methods.items():
            require(
                v["groups"] == v["passing-input"] + v["insufficient"] + v["eligible"]
                and v["eligible"] == v["miss"] + v["proposed"],
                "denominator",
            )
            if grade:
                require(v["proposed"] == v["accepted"] + v["rejected"], "grade denominator")
                mine = solved[label][method]
                v["tasks"] = len({n for n, i in mine})
                v["compose_only"] = len(solved[label]["compose"] - mine)
                v["other_only"] = len(mine - solved[label]["compose"])
    return table


def verify_files(public, grade=None):
    packet = load(public)
    checked = load(grade) if grade else None
    if grade:
        require(checked["public"] == sha(public.read_bytes()), "different public decisions")
    return verify(packet, checked)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("public", type=Path)
    p.add_argument("grade", type=Path, nargs="?")
    opt = p.parse_args()
    print(json.dumps(verify_files(opt.public, opt.grade), indent=2))
