"""Challenge the frozen nominations after all method decisions have been sealed."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from mosaic.workspace import digest

from .challenge import execute
from .evidence import read, save
from .native import apply_bytes
from .partition_study import TASKS, checkout, fetch, get_tree, restore
from .sources import DATA, apply
from .study import atomic

SCRIPT = Path(__file__).resolve().with_name("partition_edges.py")


def positive(case):
    blocks = []
    for item in read(DATA / "upstream" / f"{case}.files"):
        name = item["filename"]
        if name.startswith("django/") and name.endswith(".py"):
            if name not in TASKS[case]["paths"] or item["status"] != "modified":
                raise ValueError("unverified reference scope")
            blocks.append(f"--- a/{name}\n+++ b/{name}\n" + item["patch"] + "\n")
    if not blocks:
        raise ValueError("missing positive control")
    return "".join(blocks).encode()


def trial(case):
    folder = DATA / "partition-trials" / case
    summary = read(folder / "summary.json")
    answer = summary["methods"]["partition"]["answer"]
    if not answer or read(folder / "sealed.json")["partition"]["answer"] != answer:
        raise ValueError("expected sealed answer")
    checked = summary["evidence"]["probe-" + answer]["patch"]
    delta = (folder / (answer + ".patch")).read_bytes()
    supplied = fetch(case)[0]
    if digest(delta) != checked:
        raise ValueError("different patch")
    out = DATA / "partition-check" / case
    out.mkdir(parents=True, exist_ok=True)
    result = {"fixture": digest(SCRIPT.read_bytes()), "experiment": digest(summary), "rows": {}}
    with checkout(case) as root:
        base = get_tree(root, case)
        expected = {"base": summary["base"], "submitted": summary["submitted"], "recovered": answer}

        def observe(name, payload):
            tree = apply(base, payload.decode()) if payload else base
            key = digest(tree)
            if key != expected.get(name, key):
                raise ValueError("tree mismatch")
            dest = out / (name + ".json")
            pin = {"tree": key, "script": result["fixture"]}
            if not dest.exists():
                if get_tree(root, case) != base:
                    raise ValueError("wrong base")
                if payload:
                    apply_bytes(root, payload)
                if get_tree(root, case) != tree:
                    raise ValueError("Git application differs")
                answers, timing = execute(case, root, SCRIPT)
                if get_tree(root, case) != tree:
                    raise ValueError("source mutated")
                restore(root, base)
                atomic(dest, {"identity": pin, "answers": answers, **timing})
            record = read(dest)
            if record["identity"] != pin:
                raise ValueError("changed experiment")
            return record

        reference = positive(case)
        answers = observe("reference", reference)
        target = answers["answers"]
        if not target or any(r[1] == "unsupported" for r in target):
            raise ValueError("invalid reference")
        repeat = observe("reference-repeat", reference)
        if repeat["answers"] != target:
            raise ValueError("unstable reference")
        result.update(
            count=len(target),
            reference=digest(target),
            controls=[{k: v for k, v in r.items() if k != "answers"} for r in (answers, repeat)],
        )
        for label, data in [
            ("base", b""),
            ("submitted", supplied),
            ("recovered", delta),
            ("repeat", delta),
        ]:
            row = observe(label, data)
            mismatches = [
                i for i, (r, s) in enumerate(zip(target, row["answers"], strict=True)) if r != s
            ]
            result["rows"][label] = {k: v for k, v in row.items() if k != "answers"}
            result["rows"][label].update(
                mismatches=dict(Counter(target[i][0] for i in mismatches)),
                observations=digest(row["answers"]),
                first=mismatches[0] if mismatches else None,
            )
            print(case, label, len(mismatches), len(target), flush=True)
        if result["rows"]["repeat"]["observations"] != result["rows"]["recovered"]["observations"]:
            raise ValueError("unstable candidate")
    atomic(out / "summary.json", result)
    return result


if __name__ == "__main__":
    result = {c: trial(c) for c in ("16950", "16560")}
    save(DATA / "partition-check" / "summary.json", result)
