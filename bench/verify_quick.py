"""Recount paid queries for both source layouts and all comparison strategies."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from .evidence import ROOT, read, require, sha
from .verify_fresh import RESULTS, read_gz, write
from .verify_separation import HELD, observations, timing

SEEDS = {"libraries": 387001, "utilities": 390001}
MODULES = {
    "libraries": set(read(ROOT / "learned_order_inputs.json")),
    "utilities": set(read(ROOT / "kernels.json")),
}
ARMS = ("quick", "joined", "flat", "index", "unsplit", "adaptive", "mapped", "full")
BUDGETS = (8, 16, 24, 32, 48, 64)
PUBLIC = RESULTS / "quick-search.json.gz"
GRADE = RESULTS / "quick-grade.json.gz"
SEAL = "df3c1bc6269bf334bd94a87f25f359ffe2948694ac006a0507fdfb8f3e86d344"
GRADE_SEAL = "806666ecbffa66a8171445cd05f5d108fb7e2744bb0b67d775d7e41bef998fe6"


def public_row(cohort, row):
    arms, programs, inputs = row["arms"], row["programs"], row["inputs"]
    n = len(MODULES[cohort])
    require(
        len(row["modules"]) == len(row["order"]) == len(row["cache"]) == n
        and set(row["modules"]) == MODULES[cohort]
        and set(row["order"]) == {f"part_{i}.py" for i in range(n)}
        and len(inputs) == len(set(inputs)) > 1
        and arms.keys() == set(ARMS),
        "incomplete pool",
    )
    observations(row, n)
    target = (1 << (n + 1)) - 1
    require(not any(programs[k]["score"] == target for k in inputs), "passing submission")
    seen = set()
    for name, arm in arms.items():
        chain = arm["chain"]
        start = inputs if name == "full" else inputs[:1]
        require(
            chain[: len(start)] == start and len(chain) == len(set(chain)) <= len(start) + 64,
            "budget, replay or duplicate",
        )
        hits = [k for k in chain if programs[k]["score"] == target]
        require(
            hits == ([arm["winner"]] if arm["winner"] else []) and (not hits or hits == chain[-1:]),
            "decision",
        )
        seen.update(chain)
        timing(arm["plan"])
    require(seen == programs.keys(), "missing program")
    timing(row["generation"])
    return {v["winner"] for v in arms.values() if v["winner"]}


def validate(public):
    plan = public["pin"]
    require(
        plan["seeds"] == SEEDS
        and plan["budget"] == 64
        and plan["arms"] == list(ARMS)
        and public["public"] is None,
        "settings",
    )
    require(
        public["rows"].keys()
        == {f"{name}-{i}" for name, start in SEEDS.items() for i in range(start, start + 12)},
        "roster",
    )
    for k, row in public["rows"].items():
        public_row(k.split("-")[0], row)


def score(row, grade):
    n = len(row["modules"])
    programs = row["programs"]
    nominations = {v["winner"] for v in row["arms"].values() if v["winner"]}
    require(grade["checks"].keys() == nominations, "missing grade")
    accepted = set()
    for key, r in grade["checks"].items():
        timing(r["cost"])
        answers = r["answers"]
        require(
            len(answers) == n
            and all(
                len(v) == 2 and all(type(x) is int and 0 <= x <= HELD for x in v) for v in answers
            ),
            "invalid grade",
        )
        if all(v == [HELD, HELD] for v in answers):
            accepted.add(key)
    stats = {}
    for name, arm in row["arms"].items():
        chain = arm["chain"]
        winner = arm["winner"]
        success = int(winner in accepted)
        paid = len(chain) - 1
        hits = Counter({f"at_{b}": int(bool(success) and paid <= b) for b in BUDGETS})
        hits.update(
            cases=1,
            accepted=success,
            misses=1 - success,
            rejected=int(bool(winner)) - success,
            paid=paid,
            nonbase_inputs=len(set(row["inputs"][1:]) & set(chain)),
            checks=max(programs[h]["score"].bit_count() for h in chain),
            restored=int(winner == grade["original"]),
        )
        hits.update(timing(arm["plan"]))
        for i, cache in enumerate(row["cache"]):
            for fid in sorted({programs[h]["files"][i] for h in chain}):
                hits.update(timing(cache[fid]))
                hits["files"] += 1
        if winner:
            for k, v in timing(grade["checks"][winner]["cost"]).items():
                hits["validation_" + k] += v
        stats[name] = hits
    extra = Counter(
        inputs=len(row["inputs"]),
        trees=len(programs),
        nominees=len(nominations),
        accepted=len(accepted),
        cases=1,
        identical=int(row["arms"]["quick"]["chain"] == row["arms"]["joined"]["chain"]),
    )
    for name in ARMS:
        a, b = stats["quick"]["accepted"], stats[name]["accepted"]
        extra["gained_" + name] += int(a > b)
        extra["lost_" + name] += int(a < b)
    return stats, extra


def verify(public, grade, *, sealed=True):
    validate(public)
    require(
        grade["public"] == sha(public)
        and public["pin"] == grade["pin"]
        and grade["rows"].keys() == public["rows"].keys(),
        "mismatched search",
    )
    require(not sealed or (sha(public) == SEAL and sha(grade) == GRADE_SEAL), "changed records")
    result = {}
    for label, records in (("search", public), ("grade", grade)):
        cost = timing(records["setup"])
        for row in records["rows"].values():
            cost.update(timing(row["cost"]))
        result[label] = cost
    for cohort in SEEDS:
        counts = Counter()
        work = Counter()
        arms = {m: Counter() for m in ARMS}
        for k, row in public["rows"].items():
            if not k.startswith(cohort + "-"):
                continue
            work.update(timing(row["generation"]))
            per, tally = score(row, grade["rows"][k])
            counts.update(tally)
            for name, bill in per.items():
                arms[name].update(bill)
        result[cohort] = {"counts": counts, "workers": work, "arms": arms}
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--public", type=Path, default=PUBLIC)
    p.add_argument("--grade", type=Path, default=GRADE)
    p.add_argument("--json", action="store_true")
    p.add_argument("--pack", type=Path)
    a = p.parse_args()
    raw = read_gz(a.public)
    if a.pack:
        grade = read_gz(a.pack)
        verify(raw, grade)
        write(a.grade, grade)
    summary = verify(raw, read_gz(a.grade), sealed=a.public == PUBLIC)
    if a.json:
        print(json.dumps(summary, indent=2))
        return
    for k in ("search", "grade"):
        print(k, summary[k])
    for k in SEEDS:
        print(k, dict(summary[k]["counts"]), summary[k]["workers"])
        for name, s in summary[k]["arms"].items():
            print(
                name,
                *(s[f"at_{b}"] for b in BUDGETS),
                *(
                    s[x]
                    for x in (
                        "accepted",
                        "misses",
                        "rejected",
                        "paid",
                        "files",
                        "nonbase_inputs",
                        "restored",
                        "checks",
                    )
                ),
                *(
                    round(s[x], 3)
                    for x in ("seconds", "cpu", "validation_seconds", "validation_cpu")
                ),
            )


if __name__ == "__main__":
    main()
