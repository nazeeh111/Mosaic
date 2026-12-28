"""Reapply every member of the predeclared alignment panel before any execution."""

from __future__ import annotations

import argparse
import time
from collections import Counter

from mosaic.edits import Space
from mosaic.projection import alignments

from .evidence import ROOT, read, require, sha
from .sources import DATA, apply, manifest, read_predictions, source, unpack
from .study import atomic, patch
from .verify_fresh import RESULTS, read_gz

TASKS = read(ROOT / "alignment-inputs.json")
SCREEN = RESULTS / "alignment-screen.json.gz"
TRIALS = DATA / "alignment"


def selected(data):
    """Choose from all matching issues in lexical order. Apply the pinned exclusion list."""
    prior = (ROOT / "ALIGNMENT.md").read_text().split("```text\n", 1)[1].split("```", 1)[0]
    exclude = set(prior.split())
    return [
        c
        for c, pairs in sorted(data["broader"]["rows"].items())
        if c.startswith(("django__django-", "psf__requests-", "sympy__sympy-"))
        and c.rsplit("-", 1)[1] not in exclude
        and any(r["matched"] for r in pairs)
    ][:4]


def inputs(download=False):
    screen = read_gz(SCREEN)
    require(selected(screen) == [t["id"] for t in TASKS.values()], "predeclared selection")
    chosen = {}
    texts = {c: {} for c in TASKS}
    for c, t in TASKS.items():
        chosen[c] = [item["pair"] for item in screen["broader"]["rows"][t["id"]] if item["matched"]]
        require(
            {key for pair in chosen[c] for key in pair} == t["sources"].keys(), "submission set"
        )
    for name, submitted, counts, _ in read_predictions(manifest(expanded=True), download=download):
        for c, t in TASKS.items():
            text = submitted.get(t["id"]) or ""
            key = sha(text.encode())
            if key in t["sources"]:
                require(counts[t["id"]] == 1 and name in t["sources"][key], "submission pin")
                texts[c][key] = text
    for c, t in TASKS.items():
        require(texts[c].keys() == t["sources"].keys(), "missing inputs")
    return chosen, texts


def assemble(case, submitted, pairs):
    t = TASKS[case]
    folder = TRIALS / case
    root = folder / "source"
    source(
        "https://codeload.github.com/django/django/tar.gz/" + t["base"],
        t["archive"],
        DATA / "upstream" / (case + ".tar.gz"),
    )
    if not (folder / "base.json").exists():
        unpack(case, root, include_tests=False)
    base = {p: (root / p).read_bytes().decode() for p in t["paths"]}
    raw = {}
    programs = {}
    for key, text in sorted(submitted.items()):
        try:
            tree = apply(base, text)
        except ValueError:
            raw[key] = None
        else:
            programs[sha(tree)] = tree
            raw[key] = sha(tree)
    programs = dict(sorted(programs.items()))
    space = Space(base, list(programs.values()), propagate=True)
    masks = dict(zip(programs, space.originals, strict=True))
    matches = Counter()
    for _, site in alignments(space):
        matches[tuple(site["support"])] += 1
    kept = Counter(
        tuple(site["support"]) for site in space.propagated.values() if site["kind"] == "align"
    )
    statuses = []
    for pair in pairs:
        endpoints = [raw[k] for k in pair]
        status = "unapplied"
        if all(endpoints):
            ab = tuple(sorted(masks[k] for k in endpoints))
            if ab[0] == ab[1]:
                status = "identical"
            elif not matches[ab]:
                status = "split"
            elif not kept[ab]:
                status = "not_retained"
            else:
                status = "retained"
        statuses.append({"pair": pair, "status": status})
    record = {
        "task": t,
        "base": sha(base),
        "applications": raw,
        "inputs": list(programs),
        "pairs": statuses,
        "alignments": sum(matches.values()),
        "retained": sum(kept.values()),
        "expected_pairs": len(pairs),
    }
    for name, data in [("base", sha(base)), ("pool", record)]:
        dest = folder / (name + ".json")
        if not dest.exists():
            atomic(dest, data)
        require(read(dest) == data, "pool drift")
    for group in ("trees", "review"):
        (folder / group).mkdir(exist_ok=True)
    for k, v in {sha(base): base, **programs}.items():
        path = folder / "trees" / (k + ".json")
        if not path.exists():
            atomic(path, v)
        require(v == read(path), "snapshot drift")
        if v == base:
            continue
        diff = patch(base, v)
        review = folder / "review" / (k + ".patch")
        if not review.exists():
            review.write_bytes(diff)
        require(review.read_bytes() == diff, "patch drift")
    print(
        case,
        len(raw),
        len(programs),
        len(pairs),
        dict(Counter(item["status"] for item in statuses)),
        "retained",
        sum(kept.values()),
        flush=True,
    )
    return record


def load(case):
    folder = TRIALS / case
    pool = read(folder / "pool.json")
    require(pool["task"] == TASKS[case], "task changed")

    def tree(key):
        value = read(folder / "trees" / (key + ".json"))
        require(sha(value) == key, "tree drift")
        return value

    return pool, tree(pool["base"]), {key: tree(key) for key in pool["inputs"]}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--download", action="store_true")
    args = p.parse_args()
    start = time.monotonic()
    pairs, candidates = inputs(args.download)
    for c in TASKS:
        assemble(c, candidates[c], pairs[c])
    print("setup", round(time.monotonic() - start, 3))


if __name__ == "__main__":
    main()
