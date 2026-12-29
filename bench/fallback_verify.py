"""Recount public decisions, structural coverage, witnesses and probe charges offline."""

from __future__ import annotations

import argparse
import json
import math
from collections import Counter

from .evidence import require, sha
from .verify_fresh import RESULTS, read_gz

PUBLIC = RESULTS / "fallback-public.json.gz"
GRID = RESULTS / "fallback-grid.json.gz"
SCREEN = RESULTS / "fallback-screen.json.gz"
GATE = RESULTS / "fallback-grade.json.gz"
METHODS = {
    "select",
    "adaptive",
    "contrast",
    "paired",
    "frozen",
    "whole",
    "consensus",
    "smallest",
    "random",
    "greedy",
    "evolve",
    "additive",
    "rebase",
    "single",
    "agreement",
}
NAMES = ["format", "explicit", "prefix", "groups", "default", "ordinary", "disabled"]


def clock(raw):
    require(
        len(raw) == 2 and all(type(v) in (int, float) and 0 <= v and math.isfinite(v) for v in raw),
        "invalid clock",
    )
    return Counter(wall=raw[0], cpu=raw[1])


def measurement(record):
    score, errors, *time = record
    require(type(score) is int and 0 <= score < 128 and isinstance(errors, list), "check vector")
    if errors == ["syntax"]:
        require(score == 0, "invalid program credited")
    else:
        for name, reason in errors:
            require(
                name in NAMES
                and not score & 1 << NAMES.index(name)
                and reason
                in {"AttributeError", "KeyError", "IndexError", "ValueError", "TypeError"},
                "exception score",
            )
    return clock(time)


def universe(grid):
    """Derive all compatible choices from the conflict and requirement table."""
    conflicts = {int(k): v for k, v in grid["conflicts"].items()}
    require(set(conflicts) == {1 << i for i in range(17)}, "edit vocabulary")
    masks = [0]
    for bit, blocked in sorted(conflicts.items()):
        require(
            isinstance(blocked, int)
            and all(bool(blocked & b) == bool(others & bit) for b, others in conflicts.items()),
            "conflicts",
        )
        masks += [m | bit for m in masks if not m & blocked]
    return {m for m in masks if all(not m & a or m & b for a, b in grid["needs"])}


def verify_grid(grid):
    masks = universe(grid)
    invalid = grid["syntax"]
    require(
        len(masks) == 3072 and len(set(invalid)) == len(invalid) == 1536 and set(invalid) <= masks,
        "structural space",
    )
    require(len(grid["groups"]) == 192, "group count")
    costs = clock(grid["classify"])
    valid = {}
    for group, rep, oid, score, errors, wall, cpu in grid["groups"].values():
        require(
            len(group) == len(set(group)) == 8
            and rep == min(group, key=lambda m: (m.bit_count(), m))
            and not valid.keys() & set(group)
            and len(oid) == 64,
            "invalid representative",
        )
        costs += measurement([score, errors, wall, cpu])
        expected = dict(errors).get("disabled", "fabricated")
        require(
            not score & 64 and all(grid["direct"][str(m)] == expected for m in group),
            "disabled case",
        )
        valid.update(dict.fromkeys(group, score))
    require(
        set(grid["direct"]) == set(map(str, valid)) and valid.keys() == masks - set(invalid),
        "classification",
    )
    witness = min(valid, key=lambda m: (-valid[m].bit_count(), m.bit_count(), m))
    require(witness == 1 and valid[witness] == 63 and valid[0] == 48, "nearest witness")
    return {
        "counts": Counter(valid.values()),
        "witness": witness,
        "missing": ["disabled"],
        "timing": costs,
    }


def verify_public(trial, grid, screen):
    issue = screen["14534"]
    base, inputs = trial["base"], trial["inputs"]
    initial = [base, *inputs]
    require(
        base == grid["parent"] == issue["base"]
        and inputs == grid["inputs"] == issue["inputs"]
        and len(set(initial)) == len(initial) == 11
        and sha(trial["roster"]) == issue["manifest"],
        "initial pool",
    )
    require(
        set(trial["methods"]) == METHODS and trial["budget"] == 12 and trial["checks"] == NAMES,
        "contract",
    )
    require(
        trial["recovery_model_calls"] == 0
        and trial["original_usd"] is None
        and trial["original_seconds"] is None,
        "unknown cost",
    )
    require(
        len(screen) == 22
        and sum(len(v["inputs"]) for v in screen.values()) == 225
        and sum(v["archive"].get("applied", 0) for v in screen.values()) == 279
        and all(sum(v["archive"].values()) == 30 for v in screen.values())
        and [k for k, v in screen.items() if v["retained"]] == ["14534"],
        "scope",
    )
    require(
        Counter(r.get("exclusion", "applied") for r in trial["roster"].values()) == issue["archive"]
        and {r["tree"] for r in trial["roster"].values() if "tree" in r} == set(inputs),
        "submissions",
    )
    observations = trial["observations"]
    require(
        observations[base][0] == 48 and all(not observations[k][0] & 64 for k in inputs),
        "weak input",
    )
    summary = {}
    charged = set()
    selected = set()
    for name, arm in trial["methods"].items():
        ids = arm["trials"]
        require(
            ids[:11] == initial
            and len(ids) == len(set(ids)) <= 23
            and (name != "select" or len(ids) == 11),
            "trial accounting",
        )
        cost = clock(arm["planning"])
        for k in ids:
            cost += measurement(observations[k])
        charged.update(ids)
        best = max(ids, key=lambda k: observations[k][0].bit_count())
        hits = [k for k in ids if observations[k][0] == 127]
        require((not hits or hits == [ids[-1]]) and best == arm["best"], "nomination")
        repeated = trial["confirm"][best]["result"]
        require(repeated[:2] == observations[best][:2], "replay")
        selected.add(best)
        cost += measurement(repeated)
        summary[name] = {
            "additional": len(ids) - 11,
            "pass": bool(hits),
            "syntax": sum(observations[k][1] == ["syntax"] for k in ids),
            **cost,
        }
    require(
        charged == set(observations) and selected == set(trial["confirm"]),
        "unreported observations",
    )
    agree = trial["methods"]["agreement"]
    single = trial["methods"]["single"]
    key = agree["best"]
    require(
        [key] == issue["retained"]
        and key == single["best"]
        and key not in initial
        and observations[key][0] == 127
        and agree["trials"] == single["trials"] == initial + [key],
        "challenger tie",
    )
    item = agree["details"][key]
    sources = item["support"]
    require(
        set(sources) <= set(inputs)
        and len(sources) == 4
        and {v[0] for v in sources.values()} == {"argument", "boolean", "assignment"}
        and item["source"] == single["details"][key]["source"]
        and sources[item["source"]][2] is False,
        "supplier attribution",
    )
    return summary


BLIND_SHA = "4590ce7fc11bbba43761defebeafe4ec3870ac29a282fef541432cf6453166f2"
PUBLIC_SHA = "f00dc6054f8f18c9b5e23ffa79c6483f19e187af8942b789154f8926b4841fc1"


def covers(total, parts):
    available = clock(total)
    billed = sum(map(clock, parts), Counter())
    require(all(billed[k] <= available[k] + 0.002 for k in billed), "unaccounted measurement")


def verify_grade(public, grade):
    """Count each suite independently and require two applications of the new patch."""
    require(
        sha(PUBLIC.read_bytes()) == grade["public"] == PUBLIC_SHA
        and sha((RESULTS.parent / "fixtures/fallback_independent.py.in").read_bytes())
        == grade["oracle"]
        == BLIND_SHA,
        "sealed inputs changed",
    )
    key = public["methods"]["agreement"]["best"]
    identities = {"base": public["base"], "positive": key, "proposal-1": key, "proposal-2": key}
    identities.update({f"donor-{n}": k for n, k in enumerate(public["inputs"])})
    records = grade["results"]
    require(identities.keys() == records.keys(), "grade population")
    covers(grade["total"], [grade["setup"], *[row["total"] for row in records.values()]])
    totals = {}
    for name, rec in records.items():
        require(rec["tree"] == identities[name], "candidate identity")
        if name.startswith("proposal-"):
            require(rec["patch"] == public["confirm"][key]["patch"], "exported patch")
        require(len(rec["suite_time"]) == 3, "incomplete time")
        covers(rec["total"], [rec["preparation"], *rec["suite_time"]])
        suite, markup, blind = rec["upstream"], rec["markup"], rec["blind"]
        # unittest counts methods in testsRun but can report several
        # failing subtests of the same method, even with identical arguments.
        cases = {test.partition(" ")[0] for test in suite["failed"] + suite["errors"]}
        require(
            suite["executed"] == 26
            and suite["skipped"] == 0
            and suite["passed"] is (not cases)
            and len(cases) <= 26
            and all(
                case.startswith("forms_tests.tests.test_forms.FormsTestCase.") for case in cases
            ),
            "upstream verdict",
        )
        require(
            markup["comparisons"] == 360
            and all(type(markup[k]) is int and 0 <= markup[k] <= 360 for k in ("bad", "errors"))
            and markup["bad"] + markup["errors"] <= 360,
            "rendered inputs",
        )
        failed = blind["failed"]
        require(
            blind["total"] == 9
            and type(blind["passed"]) is int
            and blind["ok"] is (not failed)
            and {i for i, _ in failed} <= set(range(1, 10))
            and len({i for i, _ in failed}) == len(failed) == 9 - blind["passed"],
            "independent verdict",
        )
        totals[name] = [26 - len(cases), 360 - markup["bad"] - markup["errors"], blind["passed"]]
    require(totals["base"] == [24, 30, 1] and totals["positive"] == [26, 360, 9], "bad controls")
    require(totals["proposal-1"] == totals["proposal-2"] == totals["positive"], "failed nomination")
    require(
        all(
            all(n < limit for n, limit in zip(scores, [26, 360, 9], strict=True))
            for name, scores in totals.items()
            if name.startswith("donor-")
        ),
        "earlier solution",
    )
    return {"accepted": key, "scores": totals, "timing": clock(grade["total"])}


def verify_views():
    grid, public, screen = map(read_gz, (GRID, PUBLIC, SCREEN))
    return {"grid": verify_grid(grid), "methods": verify_public(public, grid, screen)}


def reconstruct(trial):
    """Rebuild every candidate in memory from pinned inputs without executing it."""
    from .fallback_pool import load
    from .fallback_trial import choose
    from .study import patch

    base, inputs, roster = load()
    require(
        sha(base) == trial["base"]
        and list(inputs) == trial["inputs"]
        and sha(roster) == sha(trial["roster"]),
        "changed inputs",
    )
    sources = {}

    def observe(k, tree):
        sources[k] = tree
        return trial["observations"][k][0]

    for name, previous in trial["methods"].items():
        replay = choose(name, base, inputs, observe)
        for field in ("trials", "best", "details"):
            require(sha(replay[field]) == sha(previous[field]), f"{name} decision drift")
    for key, record in trial["confirm"].items():
        require(sha(patch(base, sources[key])) == record["patch"], "changed replay patch")
    return base, sources


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--replay",
        action="store_true",
        help="regenerate every public decision from the archived inputs",
    )
    args = parser.parse_args()
    summary = verify_views()
    if GATE.exists():
        summary["grade"] = verify_grade(read_gz(PUBLIC), read_gz(GATE))
    if args.replay:
        reconstruct(read_gz(PUBLIC))
    print(json.dumps(summary, indent=2, sort_keys=True))
