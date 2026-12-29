"""After grading, separate unavailable original edits from search failures."""

from __future__ import annotations

import json
import random
from collections import Counter
from pathlib import Path

from .evidence import require
from .learned_order_check import PRIVATE, contributors, load, summary

RESULTS = Path(__file__).parent / "results"


def published(part):
    return load(RESULTS / f"learned-order-{part}.json.gz")


def availability(group, job, sites):
    """Replay the injected site indices, using only line numbers from the completed panel."""
    name, seed = group["name"], job["seed"]
    rng = random.Random(f"faults:{name}:{seed}")
    broken = set(rng.sample(sites, min(len(sites) - 1, 3 + seed % 2)))
    lines = [key[0] for key in job["keys"]]
    require(lines == sorted(set(lines)), "line order")
    mask = sum(1 << i for i, line in enumerate(lines) if line in broken)
    return mask, len(broken.difference(lines))


def report(public, grade):
    data = summary(public, grade)
    counts, boolean = Counter(), Counter()
    checks = iter(grade["rows"])
    for group in public["cases"]:
        # Exactly one reversible site per line. Across the 24 pools all sites occurred.
        sites = sorted({key[0] for job in group["jobs"] for key in job["keys"]})
        require(len(sites) == group["sites"], "cannot recover all site indices")
        delta = 0
        for job in group["jobs"]:
            if job["status"] != "searched":
                continue
            check = next(checks)
            mask, missing = availability(group, job, sites)
            solved = set()
            for method, trial in job["methods"].items():
                if trial["answer"] is not None:
                    require(
                        not missing
                        and mask == trial["answer"]
                        and trial["hash"] == check["reference"]
                        and check["methods"][method]["hidden"] == [PRIVATE, PRIVATE],
                        "answer differs from the original",
                    )
                    solved.add(method)
                else:
                    require(
                        missing or mask not in dict(trial["trace"]), "original missed by checker"
                    )
            if "select" in solved:
                continue
            counts["failed"] += 1
            counts[f"missing_{missing}"] += 1
            counts["found_by_any"] += bool(solved)
            if not missing:
                needed = contributors(job["runs"], mask)
                counts[f"needs_{needed}"] += 1
                counts["available_missed"] += not solved
                counts["available_missed_multi"] += not solved and needed > 1
            swing = int("boolean-votes" in solved) - int("boolean" in solved)
            boolean["gains"] += swing > 0
            boolean["losses"] += swing < 0
            delta += swing
        boolean[group["name"]] = delta
    return {**data, "availability": counts, "boolean_transfer": boolean}


if __name__ == "__main__":
    print(json.dumps(report(published("public"), published("grade")), indent=2))
