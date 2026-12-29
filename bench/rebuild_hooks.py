"""Rebuild both single-worker baselines and compare every archived submission, without Mosaic."""

from __future__ import annotations

import tempfile
from pathlib import Path

from .rebuild_django import archive, identity, submit, syntax
from .verify_recovery import HERE, export, read, require, sha, unpack, verified

CASE = "11292"


def move(base, donor):
    """Transfer a donor's entire replacement from line 296 to before line 289."""
    (name,) = base
    before = base[name].splitlines(True)
    after = donor[name].splitlines(True)
    start, dest = 295, 288
    end = start + len(after) - len(before) + 1
    require(
        before[start].strip() == b"pass"
        and before[dest].strip() == b"self.add_arguments(parser)"
        and start < end
        and before[:start] == after[:start]
        and before[start + 1 :] == after[end:],
        "not a single replacement",
    )
    return {name: b"".join(before[:dest] + after[start:end] + before[dest:])}


def cohort(data, case, pool):
    task = read(HERE / "alignment-inputs.json")[case]
    require(task == pool["task"], "task changed")
    raw = verified(data / "upstream" / (case + ".tar.gz"), task["archive"])
    base = unpack(raw, task["paths"])
    require(identity(base) == pool["base"], "base mismatch")
    records, inputs = {}, {}
    for _, name, rows, success in archive(data, {case: task}):
        entry = records[name] = {"reported_success": success, "count": len(rows)}
        if len(rows) != 1:
            entry["status"] = "not_unique"
            continue
        delta = (rows[0].get("model_patch") or "").encode()
        key = sha(delta)
        entry["patch"] = key
        with tempfile.TemporaryDirectory(prefix="mosaic-roster-") as tmp:
            status, value = submit(Path(tmp).resolve(), base, delta)
        entry["status"] = status
        if value:
            tree = identity(value)
            entry.update(tree=tree, syntax=syntax(next(iter(value.values()))))
            if key in task["sources"]:
                require(
                    tree == pool["applications"][key] and name in task["sources"][key],
                    "different worker",
                )
                inputs[tree] = value
    require(set(pool["inputs"]) == inputs.keys(), "different pool")
    return base, inputs, records


def baselines(data, pool):
    base, inputs, archive_rows = cohort(data, CASE, pool)
    solutions, trees = {}, {}
    for i, key in enumerate(sorted(inputs)):
        name = f"move-{i}"
        answer = move(base, inputs[key])
        solutions[name] = {
            "source": key,
            "tree": identity(answer),
            "syntax": syntax(next(iter(answer.values()))),
            "patch": sha(export(base, answer)),
        }
        trees[name] = {k: v.decode() for k, v in answer.items()}
    return trees, {"archive": archive_rows, "moves": solutions}
