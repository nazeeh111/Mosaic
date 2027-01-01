"""Static transfer split. Read MBPP+ submissions and functions as data only."""

from __future__ import annotations

import argparse
import ast
import gzip
import io
import json
import warnings
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

from .collective_data import bounded, normalized
from .evidence import ROOT, read, require, sha
from .sources import source

PINS = read(ROOT / "mbpp-sources.json")
DATA = "MbppPlus.jsonl.gz"
# Exclude tasks needing EvalPlus' special input conversions or non-exact oracles.
# See bench/SWITCH.md for the precise sources. These IDs are dataset metadata.
# fmt: off
EXCLUDE = {
    2, 7, 63, 64, 70, 75, 94, 106, 111, 115, 116, 120, 124, 132, 140, 143, 164, 222,
    232, 237, 249, 250, 252, 259, 261, 272, 273, 278, 295, 299, 307, 394, 399, 400, 401, 405,
    409, 413, 417, 421, 424, 429, 438, 444, 445, 446, 470, 473, 558, 560, 579, 580, 581, 596,
    614, 615, 616, 617, 630, 720, 722, 726, 740, 744, 750, 753, 763, 769, 780, 791, 808, 809,
}
# fmt: on


def assets(root, fetch):
    for filename, pin in PINS.items():
        repo = "mbppplus_release" if filename == DATA else "evalplus"
        url = f"https://github.com/evalplus/{repo}/releases/download/v0.2.0/{filename}"
        f = root / filename
        require(fetch or f.is_file(), "missing " + filename)
        yield filename, source(url, pin, f)


def eligible(row, counts):
    n = int(row["task_id"].split("/")[-1])
    name = row["entry_point"]
    if (
        n in EXCLUDE
        or name in {"check_str", "text_match_three", "text_starta_endb"}
        or row["atol"] != 0
    ):
        counts["special"] += 1
        return
    ref = normalized(row["canonical_solution"], name)
    if not ref or {name, *ref[0]} & {
        "len",
        "list",
        "set",
        "sorted",
        "any",
        "all",
        "__yes",
        "__no",
    }:
        counts["reference"] += 1
        return
    params, code = ref

    def trim(items):
        return {sha(x): x for x in items if len(x) == len(params) and all(map(bounded, x))}

    initial = trim(row["base_input"])
    more = trim(row["plus_input"])
    extras = [more[k] for k in sorted(more.keys() - initial.keys())]
    if (
        len(initial) < 3
        or len(initial) != len({sha(x) for x in row["base_input"]})
        or len(extras) < 20
    ):
        counts["inputs"] += 1
        return
    return {
        "fn": name,
        "args": params,
        "n": n,
        "reference": code,
        "base_count": len(initial),
        "public": list(initial.values()) + extras[:8],
        "gate": extras[8:136],
    }


def submitted(text, name):
    """Extract just the single target definition. Never import the submission."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            (fn,) = [
                s for s in ast.parse(text).body if isinstance(s, ast.FunctionDef) and s.name == name
            ]
            return normalized(ast.unparse(fn), name)
    except (SyntaxError, ValueError, RecursionError, OverflowError):
        return None


def inventory(root, fetch=False):
    rows = []
    samples = defaultdict(dict)
    for filename, data in assets(root, fetch):
        if filename == DATA:
            rows = list(map(json.loads, gzip.decompress(data).splitlines()))
            continue
        model = filename.split("_temp_")[0]
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            for ent in archive.infolist():
                if not ent.filename.endswith("/0.py"):
                    continue
                n = int(ent.filename.split("/")[-2].removeprefix("Mbpp_"))
                require(model not in samples[n] and ent.file_size < 65000, "program identity")
                samples[n][model] = archive.read(ent).decode()
    require(
        len(rows) == 378 and len(samples) == 399 and all(len(g) == 22 for g in samples.values()),
        "release coverage",
    )
    counts = Counter()
    cases = []
    for row in rows:
        case = eligible(row, counts)
        if not case:
            continue
        programs = defaultdict(list)
        for model, text in samples[case["n"]].items():
            candidate = submitted(text, case["fn"])
            if candidate and len(candidate[0]) == len(case["args"]):
                programs[candidate[1]].append(model)
        if len(programs) < 2:
            counts["proposals"] += 1
            continue
        cases.append({**case, "variants": dict(programs)})
        counts["included"] += 1
    return sorted(cases, key=lambda c: c["n"]), dict(counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    cases, counts = inventory(args.directory, args.fetch)
    print(counts, sha(cases))
    print("Unique task and program pairs", sum(len(c["variants"]) for c in cases))
    print("Distinct reserved examples", sum(len(c["gate"]) for c in cases))
