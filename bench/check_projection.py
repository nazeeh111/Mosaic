"""Check the query observations using ordinary Python data, without importing Django or Mosaic."""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT = HERE / "results/query-projection.json"
SHAPES = {
    "objects": (),
    "all": ("id", "name"),
    "single": ("name",),
    "pair": ("name", "id"),
    "alias": ("label",),
    "list": ("id", "name"),
    "tuple": ("name",),
    "flat": ("name",),
    "named": ("name",),
    "named-pair": ("name", "id"),
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    if not isinstance(data, bytes):
        data = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def pack(folder):
    """Deduplicate synthetic row values and retain every position and timing."""
    data = read(folder / "summary.json")
    trial = read(folder.parent / "result.json")
    answer = trial["methods"]["profiled"]["answer"]
    names = {"recovered": answer["tree"], "repeat": answer["tree"] + "-repeat"}
    table = {}
    runs = {}
    values = []
    keys = sorted(read(folder / "base.json")["data"])
    for label in ("base", "terminal", "reference", "reference-repeat", "recovered", "repeat"):
        source = names.get(label, label)
        record = read(folder / (source + ".json"))
        meta = data["results"][source]
        raw = record.pop("data")
        require(sorted(raw) == keys and sha(raw) == meta["observations"], "observation drift")
        for k, v in record.items():
            require(v == meta[k], "metadata drift")
        indices = []
        for k in keys:
            value = raw[k]
            key = sha(value)
            if key not in table:
                table[key] = len(values)
                values.append(value)
            indices.append(table[key])
        runs[label] = dict(record, observations=sha(raw), indices=indices)
    control = read(folder.parents[2] / "partial" / "study" / "13406" / "calibration.json")
    return {
        "case": "13406",
        "tests": {k: control[k] for k in ("public", "full")},
        "keys": keys,
        "values": values,
        "runs": runs,
        "selection": answer,
        "prior": trial["plan"]["trial"],
        "trial": sha(trial),
    }


def projection(shape, operation, rows):
    """Evaluate the finite relation for a Query round trip, including column order."""
    examples = enumerate(("green", "", "green", "café"), 1)
    if rows == "none":
        return []
    selected = [(i, name) for i, name in examples if rows == "four" or name == "green"]
    if operation == "slice":
        selected = selected[:1]
    # The source query orders by primary key. Distinct still selects that key.
    result = []
    for i, name in selected:
        if shape == "objects":
            result.append(["model", i, name])
            continue
        fields = SHAPES[shape] + (("marker",) if operation == "annotate" else ())
        result.append(["mapping", [[f, i if f in ("id", "marker") else name] for f in fields]])
    return result


def check(data):
    keys = data["keys"]
    values = data["values"]
    runs = data["runs"]
    fixture = sha((HERE / "query_grid.py").read_bytes())
    operations = ("original", "clone", "slice", "annotate", "distinct")
    grid = itertools.product(
        SHAPES, operations, ("four", "two", "none"), ("direct", "whole", "query")
    )
    require(keys == sorted("/".join(k) for k in grid), "incomplete grid")
    require(
        set(runs) == {"base", "terminal", "reference", "reference-repeat", "recovered", "repeat"},
        "runs",
    )
    for earlier, repeat in (("recovered", "repeat"), ("reference", "reference-repeat")):
        for k in ("tree", "observations", "indices", "identity"):
            require(runs[earlier][k] == runs[repeat][k], "replication mismatch")
    require(
        runs["recovered"]["tree"] == data["selection"]["tree"]
        and runs["recovered"]["identity"]["patch"] == data["selection"]["patch"],
        "wrong patch",
    )
    require(len({v["tree"] for v in runs.values()}) == 4, "expected distinct implementations")
    outcomes = {}
    for label, r in runs.items():
        require(r["identity"]["fixture"] == fixture, "different comparison script")
        require(
            all(type(i) is int and 0 <= i < len(values) for i in r["indices"]),
            "invalid observation",
        )
        raw = {k: values[i] for k, i in zip(keys, r["indices"], strict=True)}
        require(sha(raw) == r["observations"], "observation mismatch")
        outcomes[label] = raw
    report = {}
    for label, record in outcomes.items():
        measures = {
            "wrong_projection": 0,
            "changed_controls": 0,
            "different_from_reference": 0,
            "exceptions": 0,
        }
        for key, value in record.items():
            shape, op, count, via = key.split("/")
            if via == "query":
                measures["wrong_projection"] += value != projection(shape, op, count)
            else:
                measures["changed_controls"] += value != outcomes["base"][key]
            measures["different_from_reference"] += value != outcomes["reference"][key]
            measures["exceptions"] += isinstance(value, dict)
        report[label] = measures
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", type=Path)
    parser.add_argument("--file", type=Path, default=DEFAULT)
    args = parser.parse_args()
    data = pack(args.pack) if args.pack else read(args.file)
    print(json.dumps(check(data), indent=2))
    if args.pack:
        args.file.write_text(json.dumps(data, separators=(",", ":"), sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
