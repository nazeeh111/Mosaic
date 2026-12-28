"""Recount the archive and the native experiment without importing Mosaic."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import re
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
FILE = HERE / "results/fragment-comparison.json.gz"
SCREEN = HERE / "results/fragment-screen.json"
LIMITS = {
    "fmtlib__fmt-3158": 7,
    "fmtlib__fmt-3863": 31,
    "jekyll__jekyll-8761": 63,
    "jekyll__jekyll-8771": 63,
}
POLICIES = (
    "selection",
    "prior",
    "files",
    "unranked",
    "integrated",
    "paired",
    "additive",
    "greedy",
    "evolve",
    "random",
)


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def encode(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode()


def read(path):
    return json.loads(path.read_bytes())


def elapsed(row):
    for k in ("wall", "cpu"):
        check(type(row[k]) in (float, int) and math.isfinite(row[k]) and row[k] >= 0, "bad timing")
    return Counter({"cpu": row["cpu"], "wall": row["wall"]})


def inventory(data):
    costs = read(HERE / "results/multilingual.json")["cases"]
    pins = read(HERE / "fragment-inputs.json")
    check(
        data.keys() == costs.keys() == read(HERE / "multilingual.json")["inputs"].keys(),
        "wrong archive coverage",
    )
    check({k for k, r in data.items() if r["partial_events"]} == pins.keys(), "wrong file coverage")
    result = Counter(episodes=len(data))
    for case, row in data.items():
        for k in ["calls", "reported_usd", "observed_span_s"]:
            check(row[k] == costs[case][k], "changed charge")
            result[k] += row[k]
        if case not in pins:
            check("events" not in row, "unexpected file observations")
            continue
        check(len(row["events"]) == row["partial_events"] and not row["truncated"], "missing files")
        check(len({e["label"] for e in row["events"]}) == len(row["events"]), "repeated label")
        check(all(e["path"] in pins[case]["files"] for e in row["events"]), "file scope")
        extra = {e["tree"] for e in row["events"] if e["new"]}
        check(len(extra) == row["additional"], "wrong additional count")
        result.update(
            eligible=1, events=len(row["events"]), extra=len(extra), gains=int(bool(extra))
        )
        result["rejected"] += len(row["rejected"])
        for key in ["strict", "capture", "scan", "setup"]:
            elapsed(row[key])
    return result


def verify(cases, data):
    check(cases.keys() == LIMITS.keys(), "incomplete comparison")
    totals = {m: Counter() for m in POLICIES}
    for case, target in LIMITS.items():
        item = cases[case]
        public = item["search"]
        check(public["case"] == case and sha(encode(public)) == item["digest"], "changed search")
        check(set(public["methods"]) == set(POLICIES), "missing policy")
        capture = data[case]
        base = public["base"]
        originals = [base, *capture["inputs"]]
        check(set(originals) == item["inputs"].keys(), "wrong independent inputs")
        tests = public["public"]

        def trial(record, phase, key, public=public, target=target, tests=tests):
            check(
                record["pin"] == public["pin"]
                and record["tree"] == key
                and record["phase"] == phase,
                "observation identity",
            )
            check(record["status"] in ("ran", "compile"), "indeterminate observation")
            if phase == "public":
                check(
                    type(record["bits"]) is int and 0 <= record["bits"] <= target, "malformed bits"
                )
                if record["status"] == "compile":
                    check(record["bits"] == 0, "compile error credited")
            elif key in tests:
                check(record["patch"] == tests[key]["patch"], "independent patch drift")
            return elapsed(record)

        common = trial(public["control"], "public", "reference") + trial(
            item["reference"], "gate", "reference"
        )
        check(
            public["control"]["bits"] == target and tests[base]["bits"] != target,
            "public calibration",
        )
        ref = item["reference"]["output"]
        check(item["inputs"][base]["output"] != ref, "bad independent control")
        for k, r in item["inputs"].items():
            common += trial(r, "gate", k)
        aligned = all(item["inputs"][k].get("output") != ref for k in originals)
        check(item["reference"]["patch"] == public["control"]["patch"], "reference mismatch")
        queried = set()
        proposed = set()
        for method, record in public["methods"].items():
            charges = common + elapsed(
                capture["strict" if method in ("selection", "prior") else "capture"]
            )
            charges += elapsed(capture["setup"]) + elapsed(record["plan"])
            phases, keys = map(list, zip(*record["trace"]))
            n = len(keys) - len(originals)
            check(0 <= n <= (0 if method == "selection" else 8), "invalid budget")
            check(
                keys[: len(originals)] == originals and len(keys) == len(set(keys)),
                "missing inputs or repeated call",
            )
            check(
                phases == ["base"] + ["input"] * (len(originals) - 1) + ["search"] * n, "role drift"
            )
            for k in keys:
                charges += trial(tests[k], "public", k)
                queried.add(k)
            answer = next((k for k in keys if tests[k]["bits"] == target), None)
            check(
                answer == record["answer"] and record["first"] == (n if answer else None),
                "wrong winner",
            )
            check(
                not answer or (n == 0 if answer in originals else answer == keys[-1]), "late stop"
            )
            status = "miss"
            if answer:
                proposed.add(answer)
                c = item["checks"][answer]
                check(len(c) == 2, "missing repeat")
                for i, r in enumerate(c, 1):
                    charges += trial(r, f"confirm{i}", answer)
                check(c[0].get("output") == c[1].get("output"), "unstable repeat")
                status = (
                    "rejected"
                    if c[0].get("output") != ref
                    else "selected"
                    if answer in originals
                    else "new"
                    if aligned
                    else "alternative"
                )
            result = totals[method]
            result.update(charges)
            result.update(
                calls=capture["calls"],
                reported_usd=capture["reported_usd"],
                span=capture["observed_span_s"],
                extra=n,
                public=len(keys),
                independent=len(originals) + 2 * bool(answer),
            )
            result[status] += 1
        check(queried == tests.keys() and proposed == item["checks"].keys(), "unused observations")
    return totals


def check_sources(screen, root, traces):
    """Check raw archive selectors and Git IDs directly against the materialized files."""
    pins = read(HERE / "fragment-inputs.json")
    catalog = read(HERE / "multilingual.json")["inputs"]
    for case, pin in pins.items():
        capture = screen[case]
        entry = catalog[case]
        raw = (traces / entry["trajectory"]).read_bytes()
        check(sha(raw) == entry["sha256"], "wrong archive bytes")
        data = json.loads(raw)
        base = {p: (root / "files" / case / p).read_bytes() for p in pin["files"]}
        check({p: sha(b) for p, b in base.items()} == pin["files"], "base file drift")
        stored = read(root / "review" / case / "sources.json")
        originals = stored["originals"]
        check(
            [sha(encode(t)) for t in originals] == capture["inputs"] and len(originals) == 1,
            "ambiguous original",
        )
        sparse = {sha(encode(t)): t for t in stored["fragments"]}
        check(sparse.keys() == {e["tree"] for e in capture["events"]}, "file observations changed")

        def blob(raw):
            return hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()

        def match(text, tree, base=base):
            ids = {}
            for raw in re.split(r"(?m)^diff --git a/", text)[1:]:
                lines = raw.splitlines()
                a, b = lines[0].split(" b/")
                check(a == b and a in base and b not in ids, "unexpected file path")
                before, after = lines[1].split()[1].split("..")
                check(blob(base[a]).startswith(before), "wrong original blob")
                check(blob(tree[b].encode()).startswith(after), "wrong changed blob")
                ids[b] = after
            check(ids.keys() == tree.keys(), "file list changed")

        match(data["info"]["submission"], originals[0])
        commands = {}
        for i, m in enumerate(data["messages"]):
            if m["role"] == "assistant":
                for action in m.get("extra", {}).get("actions", []):
                    commands[action.get("tool_call_id")] = action.get("command")
        for event in capture["events"]:
            msg = data["messages"][int(event["label"].removeprefix("diff-"))]
            file = event["path"]
            check(
                msg["role"] == "tool" and msg["extra"]["returncode"] == 0,
                "not successful tool output",
            )
            check(
                commands[msg["tool_call_id"]].split() == ["git", "diff", file],
                "wrong file selection",
            )
            part = sparse[event["tree"]]
            match(msg["extra"]["raw_output"], part)
            check(
                event["new"]
                == (part[file] != originals[0][file] and part[file].encode() != base[file]),
                "incorrect new-file claim",
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", type=Path, help="directory containing the four completed studies")
    parser.add_argument("--file", type=Path, default=FILE)
    parser.add_argument("--screen", type=Path, default=SCREEN)
    parser.add_argument("--sources", type=Path, help="materialized screen directory")
    parser.add_argument("--traces", type=Path, default=HERE.parent / "work" / "sept2")
    args = parser.parse_args()
    screen = read(args.screen)
    if args.sources:
        check_sources(screen, args.sources, args.traces)
        print("Verified file selectors, base and result blobs")
    print("Screen", inventory(screen))
    if args.pack:
        cases = {case: read(args.pack / case / "graded.json") for case in LIMITS}
    else:
        cases = json.loads(gzip.decompress(args.file.read_bytes()))
    results = verify(cases, screen)
    for case, record in sorted(cases.items()):
        table = record["search"]["public"]
        print(case, len(table), Counter(t["status"] for t in table.values()))
    print("Method New Select Rejected Miss Extra Public Independent CPU Wall USD Calls Span")
    for m, row in results.items():
        print(
            m,
            *(
                round(row[k], 4)
                for k in (
                    "new",
                    "selected",
                    "rejected",
                    "miss",
                    "extra",
                    "public",
                    "independent",
                    "cpu",
                    "wall",
                    "reported_usd",
                    "calls",
                    "span",
                )
            ),
        )
    if args.pack:
        with args.file.open("xb") as stream:
            stream.write(gzip.compress(encode(cases), mtime=0))
        check(json.loads(gzip.decompress(args.file.read_bytes())) == cases, "bad readback")


if __name__ == "__main__":
    main()
