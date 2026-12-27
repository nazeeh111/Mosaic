"""Separately adjudicate 16560 inputs that could not reach test execution."""

from __future__ import annotations

import re

from mosaic.workspace import digest

from .evidence import read, save
from .exposure import BASE, pools
from .native import apply_bytes
from .partition_study import TASKS, checkout, fetch, get_tree, invoke, restore
from .sources import build_pool
from .study import atomic, patch

CASE = "16560"


def classify(raw):
    if "error" not in raw:
        if not raw.get("skipped") and len(raw["passed"]) == 74:
            return "passed" if all(raw["passed"].values()) else "failed"
        return "unknown"
    lines = raw["error"].splitlines()
    category = lines[-1].partition(":")[0] if lines else ""
    # Require a concrete frame at an editable source in this checkout.
    paths = [
        p
        for p in TASKS[CASE]["paths"]
        if re.search("/" + re.escape(p) + r'", line \d+', raw["error"])
    ]
    if (
        category in ("SyntaxError", "IndentationError", "TypeError", "NameError", "AttributeError")
        and paths
    ):
        return category
    return "unknown"


def main():
    source = read(BASE / CASE / "results.json")
    _, _, report = fetch(CASE)
    names = sorted(report["FAIL_TO_PASS"]["success"] + report["PASS_TO_PASS"]["failure"]) + sorted(
        report["PASS_TO_PASS"]["success"]
    )
    out = BASE / "input-check"
    out.mkdir(exist_ok=True)
    group = pools([CASE])[CASE]
    with checkout(CASE) as repo:
        base, inputs = build_pool(CASE, repo, group)
    if group != source["eligibility"] or digest(base) != source["base"]:
        raise ValueError("different original inputs")
    originals = {digest(t): t for t in inputs.values()}
    unknowns = {
        k: originals[k]
        for k in source["inputs"]
        if source["evidence"]["gate-" + k]["passed"] is None
    }
    answer = source["pool"]["transfer"]["answer"]
    recovered = (BASE / CASE / (answer + ".patch")).read_bytes()
    if digest(recovered) != source["evidence"]["gate-" + answer]["patch"]:
        raise ValueError("different candidate")
    summary = {"trial": digest(source), "answer": answer, "retests": {}}
    for repeat in range(2):
        with checkout(CASE) as root:
            for key in [answer, *sorted(unknowns)]:
                delta = recovered if key == answer else patch(base, unknowns[key])
                if digest(delta) != source["evidence"]["gate-" + key]["patch"]:
                    raise ValueError("patch identity")
                dest = out / f"{repeat}-{key}.json"
                if not dest.exists():
                    apply_bytes(root, delta)
                    if digest(get_tree(root, CASE)) != key:
                        raise ValueError("wrong Git application")
                    raw = invoke(CASE, root, {"names": names})
                    if digest(get_tree(root, CASE)) != key:
                        raise ValueError("modified source")
                    atomic(dest, {"tree": key, "patch": digest(delta), "report": raw})
                    restore(root, base)
                data = read(dest)
                if (data["tree"], data["patch"]) != (key, digest(delta)):
                    raise ValueError("changed adjudication")
                raw = data["report"]
                verdict = classify(raw)
                print(repeat, key[:8], verdict, flush=True)
                item = {
                    "verdict": verdict,
                    "patch": digest(delta),
                    "raw": digest(raw),
                    "cpu": raw["cpu"],
                    "seconds": raw["seconds"],
                    "executed": len(raw.get("passed", {})),
                }
                summary["retests"].setdefault(key, []).append(item)
    save(out / "summary.json", summary)


if __name__ == "__main__":
    main()
