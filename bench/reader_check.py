"""Rebuild the finite Jekyll experiment without importing the recovery code."""

from __future__ import annotations

import argparse
import itertools
import json
import os
import subprocess
import tempfile
from pathlib import Path

from .evidence import read, require, sha

HERE = Path(__file__).resolve().parent
CASE = "jekyll__jekyll-8771"
FIXTURE = HERE / "fixtures/reader_pair.rb"
PATHS = (
    "lib/jekyll/data_entry.rb",
    "lib/jekyll/data_hash.rb",
    "lib/jekyll/readers/data_reader.rb",
    "lib/jekyll/regenerator.rb",
)
NAMES = ["rebuild_reader", "skip_nonreader"]
BASE = [[True, True, "1"], [False, False, "1"], [False, False, "1"], [False, False, "1"]]
ORIGINAL = [*BASE[:2], [True, True, "2"], [False, False, "2"]]
GOLD = [*BASE[:2], [True, False, "2"], [False, False, "2"]]
ARCHIVE = HERE / "results/reader.json.gz"


def layout(report):
    positions = []
    for b, edit in sorted(report["edits"].items(), key=lambda t: int(t[0])):
        require(
            int(b) == 1 << len(positions) and not edit["file"] and edit["start"] == edit["end"],
            "expected insertion",
        )
        positions.append(
            [PATHS.index(edit["path"]), edit["start"], len(edit["text"]), sha(edit["text"])]
        )
    require(
        not report["requires"]
        and not report["wrappers"]
        and not report["inversions"]
        and not report["exchanges"],
        "unexpected dependency",
    )
    return {
        "positions": positions,
        "inputs": [[s["label"], s["mask"], s["tree"]] for s in report["snapshots"]],
    }


def universe(plan):
    # At most one insertion at each path and offset. Do not call the planner
    # or rely on its conflict masks, stopping condition or accounted cost.
    coordinates = [tuple(entry[:2]) for entry in plan["positions"]]
    require(
        len(coordinates) == 14 and all(i in [2, 3] for i, _ in coordinates), "changed edit space"
    )
    groups = {}
    for j, site in enumerate(coordinates):
        groups.setdefault(site, [0]).append(1 << j)
    masks = {sum(choice) for choice in itertools.product(*groups.values())}
    require(
        len(masks) == 3072 and all(i in masks for _, i, _ in plan["inputs"]), "incorrect universe"
    )
    return masks


def rebuild(root, plan):
    pin = read(HERE / "fragment-inputs.json")[CASE]
    capture = read(HERE / "results/fragment-screen.json")[CASE]
    base = {p: (root / "files" / CASE / p).read_bytes() for p in PATHS[2:]}
    require({p: sha(t) for p, t in base.items()} == pin["files"], "source drift")
    base = {p: t.decode() for p, t in base.items()}
    reviewed = read(root / "review" / CASE / "sources.json")
    inputs = {sha(t): t for t in reviewed["originals"] + reviewed["fragments"]}
    expected = [(e["label"], e["tree"]) for e in capture["events"]] + [
        (name, capture["inputs"][0]) for name in ("diff-167", "terminal")
    ]
    require(
        expected == [(name, t) for name, _, t in plan["inputs"]]
        and set(inputs) == {t for _, t in expected},
        "archive drift",
    )
    edits = {}
    # Read the insertion out of its observed file using lengths and offsets.
    # Repeated insertions in different versions must agree byte for byte.
    for _, mask, t in plan["inputs"]:
        source = inputs[t]
        for path, txt in source.items():
            raw = base[path]
            last = extra = 0
            for j, (file, start, n, h) in sorted(
                enumerate(plan["positions"]), key=lambda e: e[1][:2]
            ):
                if PATHS[file] != path or not mask & (1 << j):
                    continue
                require(raw[last:start] == txt[last + extra : start + extra], "base span changed")
                part = txt[start + extra : start + extra + n]
                require(sha(part) == h and edits.setdefault(j, part) == part, "insertion drift")
                last = start
                extra += n
            require(raw[last:] == txt[last + extra :], "trailing drift")
    require(len(edits) == 14, "unsupported source")

    def render(mask):
        tree = base.copy()
        for j, (file, start, _, _) in sorted(
            enumerate(plan["positions"]), key=lambda e: e[1][:2], reverse=True
        ):
            if mask & (1 << j):
                name = PATHS[file]
                tree[name] = tree[name][:start] + edits[j] + tree[name][start:]
        return tree

    for _, mask, t in plan["inputs"]:
        require({p: render(mask)[p] for p in inputs[t]} == inputs[t], "non-reproducing source")
    return render


def reference(root, base):
    patch = (root / "tasks" / CASE / "gold.patch").read_bytes()
    require(
        sha(patch) == read(HERE / "fragment-inputs.json")[CASE]["documents"]["gold.patch"],
        "control changed",
    )
    with tempfile.TemporaryDirectory() as tmp:
        for name, text in base.items():
            dest = Path(tmp) / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(text)
        subprocess.run(
            [
                "git",
                "apply",
                "--no-index",
                "--whitespace=nowarn",
                *["--include=" + p for p in PATHS],
                "-",
            ],
            cwd=tmp,
            input=patch,
            check=True,
        )
        return {p: (Path(tmp) / p).read_text() for p in PATHS}


def independent(root, plan, out=None):
    render = rebuild(root, plan)
    candidates = sorted(universe(plan))
    controls = {"base": render(0), "submitted": render(63), "control": reference(root, render(0))}
    with tempfile.TemporaryDirectory() as tmp:
        env = {"PATH": os.environ["PATH"], "HOME": tmp, "LANG": "en_US.UTF-8", "TZ": "UTC"}
        command = ["ruby", "--disable-gems", str(FIXTURE)]
        with subprocess.Popen(
            command, cwd=tmp, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=env
        ) as child:

            def observe(k, tree):
                print(json.dumps([k, [tree.get(p) for p in PATHS]]), file=child.stdin, flush=True)
                key, observed = json.loads(child.stdout.readline())
                require(key == k, "different program")
                return observed

            verdicts = {k: observe(k, t) for k, t in controls.items()}
            print(verdicts, flush=True)
            try:
                require(
                    verdicts == {"base": BASE, "submitted": ORIGINAL, "control": GOLD},
                    "broken control",
                )
                if out:
                    pin = sha([plan, sha(FIXTURE.read_bytes()), verdicts])
                    done = []
                    if out.exists():
                        for line in out.read_text().splitlines():
                            mask, tree, _, record = json.loads(line)
                            require(
                                mask == candidates[len(done)]
                                and tree == sha(render(mask))
                                and record == pin,
                                "changed checkpoint",
                            )
                            done.append(mask)
                    with out.open("a") as stream:
                        for mask in candidates[len(done) :]:
                            tree = render(mask)
                            result = observe(mask, tree)
                            print(
                                json.dumps([mask, sha(tree), result, pin], separators=(",", ":")),
                                file=stream,
                                flush=True,
                            )
            finally:
                child.stdin.close()
                require(child.wait(timeout=30) == 0, "fixture failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    independent(args.root, layout(read(args.report)), args.out)
