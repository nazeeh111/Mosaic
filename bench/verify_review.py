"""Recheck the reviewed decisions against the pre-existing historical scorer."""

from __future__ import annotations

import argparse
import runpy
from collections import Counter
from pathlib import Path

from .evidence import ROOT, read, require, sha
from .verify_fresh import RESULTS, read_gz, write
from .verify_separation import timing

HERE = ROOT / "results/challenge/transfer"
OUT = RESULTS / "review.json.gz"


def collect(directory):
    return {
        "pin": read(directory / "pin.json"),
        "rows": {p.stem: read(p) for p in directory.glob("??-??.json")},
    }


def verify(data):
    table = HERE / "transfer.json"
    require(
        sha(table.read_bytes())
        == "c54167c5f9c07a62380e7368cde4e559f151c764df578d3180201f27ccc57fe7",
        "changed transfer study",
    )
    panel = read(table)
    judge = HERE / "judge.py"
    require(sha(judge.read_bytes()) == panel["scorer"], "different judge")
    historical = runpy.run_path(str(judge))["historical"]
    cases = panel["cohort"]["pairs"]
    new = data["corrected"]
    first = data.get("initial", new)
    require(first["rows"].keys() == new["rows"].keys() == cases.keys(), "roster")
    require(
        all(v == first["pin"][k] for k, v in new["pin"].items() if k != "bench/review_study.py"),
        "harness changed",
    )
    totals = {k: Counter() for k in ("passive", "static", "explore", "review", "rescue", "overall")}
    for name, case in cases.items():
        row = new["rows"][name]
        old = first["rows"][name]
        require(
            row["methods"].keys() == {"passive", "static", "explore"} == old["methods"].keys(),
            "arms",
        )
        totals["overall"].update(timing(row["time"]))
        initial = row["rescue"]
        calls = initial["input_verdicts"]
        goal = initial["target"]
        require(
            len(calls) == 5
            and calls == old["rescue"]["input_verdicts"]
            and calls[-1] == goal
            and all(type(v) is int and 0 <= v < goal for v in calls[:-1])
            and initial["diagnosis"]
            and initial["multi"]
            and not initial["inference"]
            and initial["attempts"] == 1
            and initial["tests"] == 8,
            "first recovery",
        )
        require(
            initial["winner"] != row["union"]
            and row["grade"]["earlier"]["exit"] == [1, 1]
            and row["grade"]["union"]["exit"] == [0, 0],
            "independent regression",
        )
        totals["rescue"].update(timing(initial["time"]))
        for k, obs in row["methods"].items():
            prev = old["methods"][k]
            require(
                all(
                    prev.get(f) == obs.get(f)
                    for f in (
                        "exit",
                        "basis",
                        "call",
                        "versions",
                        "input",
                        "observations",
                        "additional",
                    )
                ),
                "decision changed during regrade",
            )
            stats = totals[k]
            stats.update(timing(obs["time"]))
            stats["trials"] += 1
            if "cost" in obs:
                require(obs["cost"]["recovery_model_calls"] == 0, "unexpected inference")
                stats["calls"] += obs["cost"]["calls"]
            if "arguments" not in obs:
                require(not obs.get("family") and not obs.get("review"), "missing judgment")
                continue
            require(
                obs["call"] == case["entry"]
                and obs["versions"] == [initial["winner"], row["union"]]
                and obs["additional"] == [[row["union"], "passed"]]
                and obs["input"] == sha(obs["arguments"]),
                "basis",
            )
            label = historical(name, obs["arguments"], *obs["versions_checked"])
            require(label == obs["family"], "historical grade")
            stats["supported"] += int(bool(label))
            if k == "explore" and label:
                reviewed = obs["review"]
                require(
                    reviewed["exit"] == 0
                    and reviewed["tree"] == row["union"]
                    and reviewed["tests"] == 4
                    and reviewed["cost"]["recovery_model_calls"] == 0,
                    "failed review",
                )
                totals["review"].update(timing(reviewed["time"]))
                totals["review"]["verified"] += 1
    return totals


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pack", type=Path)
    p.add_argument("--run", type=Path)
    a = p.parse_args()
    if a.pack:
        record = {
            "initial": collect(a.pack / "review-run"),
            "corrected": collect(a.pack / "review-final"),
        }
        verify(record)
        write(OUT, record)
    data = {"corrected": collect(a.run)} if a.run else read_gz(OUT)
    if not a.run:
        require(
            sha(data) == "36e3ee6888910d21add476acbf4bdc8ca69aaa07dfcd7bab5b27f38e46873df8",
            "study digest",
        )
    for name, counts in verify(data).items():
        print(name, dict(counts))
    print(sha(data))


if __name__ == "__main__":
    main()
