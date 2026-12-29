"""Reconstruct the source-free comparison inputs and validate all patches with Git."""

from __future__ import annotations

import argparse
import gzip
import json
import tempfile
from pathlib import Path
from types import SimpleNamespace

from mosaic.audit import validated
from mosaic.diagnosis import examples, nearest
from mosaic.ledger import Ledger
from mosaic.workspace import Workspace, digest, git

from .example_patches import HERE, PINS, load
from .verify_experience import PUBLIC, check, regenerate


def build(trace, names, task, valid, render, workspace, patches):
    keep = sum(1 << names.index(i) for i in task["preserve"])
    witness = render(task["witness"])
    base = digest(witness)
    options = {}
    for key, row in {r["tree"]: r for r in trace}.items():
        passed = row["passed"]
        if passed is None or row.get("unknown") or not valid(row["mask"]):
            continue
        if key == base:
            check(passed == keep, "witness mismatch")
        gain = passed & ~keep
        if not gain:
            continue
        tree = render(row["mask"])
        check(digest(tree) == key, "program identity")
        data = Workspace.patch(workspace, tree, base=witness)
        patches[base, key] = witness, data, tree
        options[key] = [gain, len(data), (keep & ~passed).bit_count(), digest(data)]
    order = examples(trace, names, task, valid)["by_tree"]
    return {
        "witness": base,
        "missing": ((1 << len(names)) - 1) ^ keep,
        "options": options,
        "current": list(order),
    }


def apply_all(patches):
    """Batch independent patches under separate paths in a single Git process."""
    with tempfile.TemporaryDirectory() as folder:
        payload = []
        expected = {}
        for before, data, after in patches.values():
            for path in before:
                if before[path] == after[path]:
                    continue
                file = Path(folder) / f"file-{len(expected)}"
                file.write_bytes(before[path].encode())
                expected[file] = after[path].encode()
                # Change only filenames in the three-line header. Never rewrite a hunk.
                header = "diff --git a/{0} b/{0}\n--- a/{0}\n+++ b/{0}\n"
                original = header.format(path).encode()
                check(data.count(original) == 1, "unexpected diff format")
                data = data.replace(original, header.format(file.name).encode())
            payload.append(data)
        git(folder, "apply", "--no-index", "--whitespace=nowarn", "-", data=b"".join(payload))
        check(all(f.read_bytes() == text for f, text in expected.items()), "wrong patch result")


def reports(root, panel, patches):
    result = {}
    for case, pin in PINS[panel].items():
        path = root / case
        with Ledger(path) as ledger:
            _, report, space, task = validated(ledger, path / "results" / pin[:20] / "report.json")
            check(digest(report) == pin, "report changed")
            result[case] = build(
                report["trace"],
                report["names"],
                task,
                space.valid,
                space.render,
                ledger.ws,
                patches,
            )
    return result


def controlled(patches):
    from .kernels import Kernel

    for path, pin in PINS["controlled"].items():
        check(digest((HERE / path).read_bytes()) == pin, "changed experiment")
    cases = {}
    names = list(range(48))
    kernel = None
    with gzip.open(HERE / "results/experience.jsonl.gz") as f:
        for raw in f:
            episode = json.loads(raw)
            if kernel is None or kernel.name != episode["kernel"]:
                kernel = Kernel(episode["kernel"])
            seed = episode["seed"]
            base, originals, render, _ = regenerate(kernel, seed)
            ws = SimpleNamespace(base={"unit.py": base}, files={})
            check(
                digest(ws.base) == episode["source"] and originals == episode["original"],
                "changed workers",
            )
            for method, arm in episode["decisions"].items():
                rows = dict(arm["trace"])
                if PUBLIC in rows.values():
                    continue
                anchor = nearest(rows)
                task = {
                    "witness": anchor,
                    "preserve": [i for i in names if rows[anchor] >> i & 1],
                    "missing": [i for i in names if not rows[anchor] >> i & 1],
                }
                trees = {m: {"unit.py": render(m)} for m in rows}
                trace = [
                    {"mask": m, "passed": v, "tree": digest(trees[m])} for m, v in arm["trace"]
                ]
                cases[f"{kernel.name}/{seed}/{method}"] = build(
                    trace, names, task, rows.__contains__, trees.__getitem__, ws, patches
                )
    return cases


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--copies", type=Path, help="directory of private ledger copies")
    args = parser.parse_args()
    recorded = load()
    patches = {}
    check(controlled(patches) == recorded["controlled"], "controlled panel changed")
    if args.copies:
        for panel in ("archive", "field"):
            check(reports(args.copies, panel, patches) == recorded[panel], "report tables changed")
    apply_all(patches)
    print(f"Verified {len(patches)} distinct witness-to-example patches with Git.")
