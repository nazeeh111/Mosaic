"""Post hoc comparison of all 19783 merge successes with the same 266 observations."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from mosaic.workspace import digest

from .bounds import choices
from .challenge import SCRIPT, execute
from .native import apply_bytes, checkout, read, upstream_diff
from .sources import DATA, build_pool, candidates, manifest, prepare
from .study import atomic, patch


def main():
    case = "19783"
    folder = DATA / "bounds" / case
    history = json.loads(
        Path(__file__).with_name("results").joinpath("challenge.json").read_bytes()
    )[case]
    original = json.loads((folder / "results.json").read_bytes())
    targets = {k for k, v in original["extra"].items() if v["passed"]}
    pin = manifest()
    prepare(pin, case)
    pool = candidates(pin, [case])[case]
    with checkout(case, tests=False) as root:
        base, inputs = build_pool(case, root, pool)
        trees, summary = choices(base, inputs, pool)
        if {k: v["proposals"] for k, v in summary.items()} != {
            k: v["proposals"] for k, v in original["methods"].items()
        }:
            raise ValueError("proposal set changed")
        apply_bytes(root, upstream_diff(case, False))
        reference, bill = execute(case, root)
        if (
            len(reference) != 266
            or digest(reference) != history["reference"]
            or digest(SCRIPT.read_bytes()) != history["script"]
        ):
            raise ValueError("reference changed")
    record = {
        "instance": original["instance"],
        "reference": digest(reference),
        "controls": bill,
        "observations": len(reference),
        "results": {},
    }
    with checkout(case, tests=True) as root:
        for key in sorted(targets):
            delta = patch(base, trees[key])
            if digest(delta) != original["extra"][key]["patch"]:
                raise ValueError("accepted bytes changed")
            apply_bytes(root, delta)
            if digest(read(root, case)) != key:
                raise ValueError("Git replay mismatch")
            answers, timing = execute(case, root)
            if digest(read(root, case)) != key:
                raise ValueError("checker changed source")
            failures = Counter(a[0] for a, b in zip(reference, answers, strict=True) if a != b)
            record["results"][key] = {
                **timing,
                "mismatches": dict(failures),
                "digest": digest(answers),
            }
            print(key[:10], sum(failures.values()), flush=True)
            for p, text in base.items():
                (root / p).write_bytes(text.encode())
            atomic(folder / "comparison.json", record)


if __name__ == "__main__":
    main()
