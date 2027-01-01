"""Count the surviving choices on the installed, selected case, using only the receipt."""

from __future__ import annotations

from itertools import permutations

from .evidence import read, require, sha
from .verify_collective import accounting, load
from .verify_lattice import ARCHIVES, RESULTS
from .verify_switch import partitions

NATIVE = RESULTS / "switch-native.json"
SEAL = "445161e2f12ad313bfee8bf76caa2ab47fc5c9554e807ad496555ec4defe5fea"


def verify(record):
    example = next(c for c in load(ARCHIVES[1])["cases"] if c["id"] == 159)
    ids = [example["base"], 386, 144, 166, 426]
    require(
        record["trace"]
        == [
            [role, example["keys"][i], example["values"][i][0]]
            for role, i in zip(["base", "input", "input", "search", "search"], ids, strict=True)
        ],
        "ancestor trace",
    )
    first = record["trace"]
    measured = record["measurements"]
    previous = first[1:] + first[:1]
    require(record["programs"] == [x[1] for x in previous] and len(measured) == 6, "providers")
    cols = measured[0]["facts"]["columns"]
    width = example["width"]
    full = 2**width - 1
    for observation, (_, tree, passed) in zip(measured[:-1], previous, strict=True):
        require(
            observation["role"] == "input"
            and observation["tree"] == tree
            and observation["passed"] == passed < full,
            "version",
        )
    for r in measured:
        require(
            r["facts"] == {"columns": cols, "visits": [[j, 1] for j in range(width)]}
            and r["classes"] == [0] * width,
            "one call per test and no value comparisons",
        )
    survivors = []
    attempts = 0
    for terms, yes, no in partitions(cols, width):
        if len(terms) != 1:
            continue
        for i, j in permutations(range(5), 2):
            attempts += 1
            if all(previous[i][2] >> v & 1 for v in yes) and all(
                previous[j][2] >> v & 1 for v in no
            ):
                survivors.append((cols[terms[0][0]][0], i, j))
    (step,) = record["decisions"]
    proposal = step["proposal"]
    require(
        (proposal["when"][0][0], proposal["yes"], proposal["no"]) in survivors
        and proposal
        == {"when": [[["less", 1, 2], True]], "condition": "need < remaining", "yes": 3, "no": 1},
        "decision",
    )
    require(
        attempts == step["pairs"] == 300
        and len(survivors) == step["remaining"] == 2
        and step["blocked"] == attempts - len(survivors),
        "choice accounting",
    )
    final = measured[-1]
    require(
        final["role"] == "trial"
        and final["passed"] == full
        and len(final["runs"]) == 2
        and final["runs"][0]["evidence"] < final["runs"][1]["evidence"]
        and final["tree"] == record["solution"]
        and final["tree"] not in example["keys"],
        "confirmed new tree",
    )
    accounting(record["total"], record["cost"].values())
    require(
        record["public"] == width == 18
        and record["reserved"] == 128
        and record["grid"] == 64**3
        and record["repeats"] == 2
        and record["audit"]["decision_replay"]
        and record["audit"]["consistent"]
        and record["charge"]["recovery_model_calls"] == 0
        and record["test_processes"] == 16
        and record["charge"]["processes"] == 8,
        "grade and charges",
    )
    return {
        "choices": attempts,
        "survivors": survivors,
        "condition": proposal["condition"],
        "bytes": record["bytes"],
        "repeats": record["repeats"],
    }


if __name__ == "__main__":
    r = read(NATIVE)
    require(sha(r) == SEAL, "native record changed")
    print(verify(r))
