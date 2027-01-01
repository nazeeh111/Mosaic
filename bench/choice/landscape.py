"""Count what was attainable with the measured workers, then with the entire menu."""

from __future__ import annotations

import argparse
from collections import Counter
from functools import reduce
from operator import or_
from pathlib import Path

from ..controlled import elapsed, timer
from ..evidence import read, require, sha
from ..study import atomic
from ..verify_experience import score
from ..verify_fresh import RESULTS, read_gz, write
from ..verify_records import ALL, SITES, charge
from .verify import GRADE, PUBLIC, ROSTER, SEALS

OUT = RESULTS / "choice-space.json.gz"
SEAL = "1a943858ee12d8390bc47427ebc7df1b753f7ebca7a4b3c6c0fabc28fc7ce5c1"


def generate(folder, search, grade):
    from ..record_inputs import Library
    from .study import coordinates

    folder.mkdir(parents=True, exist_ok=True)
    rows = {}
    for key in sorted(ROSTER):
        name, seed = key.split("-")
        target = folder / (key + ".json")
        start = timer()
        if not target.exists():
            k = Library(name, grade=True)
            base = k.broken(int(seed))
            require(
                sha(base) == search["rows"][key]["base"]
                and sha(k.text) == grade["rows"][key]["original"],
                "source",
            )
            as_mask, render = coordinates(k, base)
            exact = as_mask(k.text)
            answers = []
            for m in range(1 << len(k.sites)):
                text = render(m)
                require(as_mask(text) == m, "coordinate round trip")
                answers.append(list(score(text, k)))
            item = {"answers": answers, "original": exact, "cost": elapsed(start)}
            atomic(target, [sha([key, item]), item])
        h, row = read(target)
        require(h == sha([key, row]), "checkpoint")
        rows[key] = row
        print(key, len(row["answers"]), flush=True)
    result = {"grade": sha(grade), "rows": rows}
    dest = folder / OUT.name
    if not dest.exists():
        write(dest, result)
    require(result == read_gz(dest), "grade drift")
    return result


def review(search, grade, data):
    require(data["grade"] == sha(grade) and set(data["rows"]) == ROSTER, "population")
    costs = Counter()
    summary = Counter()
    by_method = {t: Counter() for t in ("model", "tips", "sweep")}
    for key, row in sorted(data["rows"].items()):
        costs.update(charge(row["cost"]))
        trial = search["rows"][key]
        answers = row["answers"]
        n = SITES[key.split("-")[0]]
        require(len(answers) == 1 << n, "incomplete landscape")
        for points, passed in answers:
            require(
                type(points) is int
                and 0 <= points <= ALL
                and type(passed) is bool
                and (not passed or points == ALL),
                "answer",
            )
        for number, v in grade["rows"][key]["tests"].items():
            require(
                answers[int(number)] == v["answers"][0]
                and answers[int(number)][0] == trial["programs"][number][1],
                "changed measurement",
            )
        require(
            type(row["original"]) is int
            and 0 <= row["original"] < len(answers)
            and answers[row["original"]] == [ALL, True],
            "original",
        )
        winners = {i for i, (_, v) in enumerate(answers) if v}
        summary.update(
            programs=len(answers),
            wins=len(winners),
            rejected=sum(p == ALL and not v for p, v in answers),
        )
        for label, stats in by_method.items():
            group = trial["pools"]["sweep" if label == "sweep" else "model"]
            masks = {m for r in group["runs"] for m in (r[-1:] if label == "tips" else r)}
            union = reduce(or_, masks)
            arm = group["arms"]["tips" if label == "tips" else "record"]
            nearest = min((m & ~union).bit_count() for m in winners)
            status = (
                "original"
                if winners & masks
                else "recovered"
                if arm["choice"] in winners
                else "reachable"
                if not nearest
                else "missing"
            )
            stats[status] += 1
            stats["edits_absent"] += nearest
            if label == "model" and status in ("missing", "reachable"):
                print(key, status, nearest)
    return summary, by_method, costs


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", type=Path)
    args = p.parse_args()
    search, grade = read_gz(PUBLIC), read_gz(GRADE)
    require(sha(search) == SEALS[PUBLIC] and sha(grade) == SEALS[GRADE], "previous results")
    data = generate(args.run, search, grade) if args.run else read_gz(OUT)
    if not args.run:
        require(sha(data) == SEAL, "published result")
    print(sha(data), *review(search, grade, data))
