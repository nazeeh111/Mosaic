"""Can one aggregate equality supply useful evidence on unfamiliar code?"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from mosaic.engine import solve
from mosaic.unittest_probe import comparison

from .controlled import elapsed, timer
from .distance_study import generate, observed
from .evidence import ROOT, read, require, sha
from .experience import NAMES, PATH, TARGET
from .kernels import evaluate, function
from .learned_order_study import space_for
from .record_inputs import MODULES, SEEDS, Library
from .study import atomic
from .verify_experience import regenerate, score
from .verify_fresh import read_gz, write

ARMS = (
    "record",
    "binary",
    "pass",
    "tips",
    "whole",
    "greedy",
    "evolve",
    "paired",
    "adaptive",
    "distance",
)
BUDGET = 8
SEARCH = "records-search.json.gz"
GRADE = "records-grade.json.gz"


def identity():
    files = sorted((ROOT.parent / "mosaic").glob("*.py"))
    files += [
        ROOT / (p + ".py")
        for p in (
            "record_inputs",
            "record_study",
            "controlled",
            "kernels",
            "distance_study",
            "learned_order_study",
            "verify_experience",
            "experience",
        )
    ]
    return sha([sys.version, *[sha(p.read_bytes()) for p in files]])


def trial(k, seed):
    start = timer()
    base, runs, sources, _ = generate(k, seed)
    tips = list(dict.fromkeys(r[-1] for r in runs))
    inputs = {"all": sources, "tips": tips}
    # An independent whitelist of complete lines. Reject any generated
    # program outside the reviewed combinations before invoking it.
    allowed = [
        set(items) for items in zip(*(t.splitlines(True) for t in [base, *sources]), strict=True)
    ]
    initial = space_for(base, sources)
    coords = dict(zip(sources, initial.originals, strict=True))
    result = {
        "source": sha(base),
        "runs": [[coords[t] for t in r] for r in runs],
        "setup": elapsed(start),
        "programs": {},
        "arms": {},
    }
    expected = [v for _, v in k.public]
    offset = seed % len(ARMS)
    for arm in ARMS[offset:] + ARMS[:offset]:
        begin = timer()
        aggregated = arm in ("record", "binary", "pass", "tips")
        space = space_for(base, inputs["tips" if arm == "tips" else "all"])
        ids = {}

        def measure(tree, role, arm=arm, aggregated=aggregated, ids=ids):
            text = tree[PATH]
            require(
                all(
                    line in choices
                    for line, choices in zip(text.splitlines(True), allowed, strict=True)
                ),
                "unexpected program",
            )
            if arm == "distance":
                event = observed(k, text)
                bits = event["passed"]
            else:
                fn = function(text, k.fn, k.env)
                actual = [evaluate(fn, args) for args, _ in k.public]
                bits = sum(
                    1 << i for i, (a, b) in enumerate(zip(actual, expected, strict=True)) if a == b
                )
                event = {"passed": int(actual == expected) if aggregated else bits}
                if aggregated and arm != "pass" and not event["passed"]:
                    hint = comparison(actual, expected)
                    if hint:
                        site, values = hint
                        if arm == "binary":
                            values = [int(x > 0) for x in values]
                        event["comparison"] = ["record", site, values]
            key = sha(text)
            require(result["programs"].setdefault(key, bits) == bits, "disagreement")
            ids[sha(tree)] = key
            return event

        answer = solve(
            space,
            ["record"] if aggregated else NAMES,
            measure,
            seed=seed,
            budget=BUDGET,
            method="separate" if aggregated else "adaptive" if arm == "distance" else arm,
            interactions=aggregated,
            compact=aggregated,
            distance=arm == "distance",
        )
        chain = [[r["mask"], ids[r["tree"]], r["decision"].get("arm")] for r in answer["trace"]]
        chosen = answer["winner"]
        if chosen is None:
            chosen = answer["residual"]["witness"]
        result["arms"][arm] = {
            "chain": chain,
            "chosen": sha(space.render(chosen)[PATH]),
            "status": answer["status"],
            "cost": elapsed(begin),
        }
    return result


def grade(k, seed, trial):
    start = timer()
    base, originals, render, _ = regenerate(k, seed)
    require(sha(base) == trial["source"], "base changed")
    text = {sha(render(m)): m for m in [0, *originals]}
    require(
        set(text) == {key for m, key, role in trial["arms"]["record"]["chain"] if role is None},
        "worker change",
    )
    by_mask = {}
    for name, arm in trial["arms"].items():
        if name == "tips":
            # The smaller terminal space can number its changed lines differently.
            continue
        for mask, key, _ in arm["chain"]:
            require(sha(render(mask)) == key and by_mask.setdefault(mask, key) == key, "edit drift")
            text[key] = mask
    terminal = sorted({m for r in trial["runs"] for m in r[-1:]})
    involved = [
        1 << i for i in range(max(terminal).bit_length()) if any(m & (1 << i) for m in terminal)
    ]
    for mask, key, _ in trial["arms"]["tips"]["chain"]:
        require(0 <= mask < 1 << len(involved), "terminal mask")
        full = sum(b for i, b in enumerate(involved) if mask & (1 << i))
        require(sha(render(full)) == key, "terminal drift")
        text[key] = full
    require(text.keys() == trial["programs"].keys(), "unattributed programs")
    original = sha(k.text)
    require(score(k.text, k) == (TARGET, True), "bad control")
    results = {"original": original, "setup": elapsed(start), "checks": {}}
    repeat = {a["chosen"] for a in trial["arms"].values()}
    for key, mask in sorted(text.items()):
        begin = timer()
        checks = [list(score(render(mask), k)) for _ in range(1 + int(key in repeat))]
        require(checks[0][0] == trial["programs"][key] and checks[0] == checks[-1], "unconfirmed")
        results["checks"][key] = {"cost": elapsed(begin), "checks": checks}
    return results


def process(folder, *, public=None):
    folder.mkdir(parents=True, exist_ok=True)
    grading = public is not None
    source = read_gz(public) if grading else None
    pin = identity()
    if grading:
        require(pin == source["code"], "search version mismatch")
    label = GRADE if grading else SEARCH
    proof = sha(source) if grading else None
    results = {"code": pin, "search": proof, "rows": {}, "modules": {}}
    for name in MODULES:
        start = timer()
        k = Library(name, grade=grading)
        require(len(k.sites) >= 4, "insufficient sites")
        results["modules"][name] = {"cost": elapsed(start), "sites": len(k.sites)}
        for seed in SEEDS:
            key = f"{name}-{seed}"
            file = folder / (label.split(".")[0] + "-" + key + ".json")
            if not file.exists():
                data = grade(k, seed, source["rows"][key]) if grading else trial(k, seed)
                doc = [pin, proof, key, data]
                atomic(file, [sha(doc), doc])
            seal, doc = read(file)
            require(seal == sha(doc) and doc[:3] == [pin, proof, key], "stale checkpoint")
            results["rows"][key] = doc[3]
        print(name, len(results["rows"]), flush=True)
    require(pin == identity(), "code changed")
    path = folder / label
    if not path.exists():
        write(path, results)
    saved = read_gz(path)
    require(
        results["rows"] == saved["rows"]
        and results["code"] == saved["code"]
        and proof == saved["search"],
        "output changed",
    )
    print(label, sha(saved))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--public", type=Path, help="grade a complete sealed search")
    args = p.parse_args()
    process(args.folder, public=args.public)
