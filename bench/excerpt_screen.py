"""Measure literal and diagnostic-corrected line displays without executing submitted code."""

from __future__ import annotations

import argparse
import gzip
import json
import re
import tempfile
from collections import Counter
from pathlib import Path

from mosaic.adapters import _mini, import_trace
from mosaic.excerpts import project
from mosaic.fragments import projected
from mosaic.ledger import Ledger
from mosaic.workspace import git

from .evidence import read, require, sha
from .fragment_screen import elapsed, now
from .sources import DATA, source
from .traces import PUBLIC

HERE = Path(__file__).resolve().parent
PINS = HERE / "excerpt-inputs.json"
RESULTS = HERE / "results/excerpt-screen.json.gz"


def sources(folder, key, pin):
    if pin["stage"] == "python":
        url = f"{PUBLIC}/trajs/{key}.traj.json"
        path = DATA / "new" / (key.rsplit("-", 1)[1] + ".traj.json")
    else:
        data = read(HERE / "multilingual.json")
        member = data["inputs"][key]
        require(member["sha256"] == pin["trace"], "different archive")
        url = f"https://raw.githubusercontent.com/SWE-bench/{data['model']}/{data['archive']}/{member['trajectory']}"
        path = DATA / "sept2" / member["trajectory"]
    trace = json.loads(source(url, pin["trace"], path))
    base = {}
    for p, h in pin.get("files", {}).items():
        src = f"https://raw.githubusercontent.com/{pin['repo']}/{pin['base']}/{p}"
        base[p] = source(src, h, folder / "files" / key / p).decode()
    return path, trace, base


def independently_splice(source, text, lo, hi):
    """Check all alignments using pairs of lines rather than substring offsets."""
    if (
        not source
        or not isinstance(text, str)
        or not text.endswith("\n")
        or len(text.encode()) > 65536
    ):
        return None
    rows = text.split("\n")[:-1]
    if len(rows) != hi - lo + 1 or re.search(
        r"(?i)[\r\0\x1b]|\b(?:truncated|output omitted|lines omitted)\b", text
    ):
        return None
    base = source.split("\n")

    def matches(side):
        return (
            [i for i in range(len(base) - 2) if base[i : i + 2] == side]
            if "".join(side).strip()
            else []
        )

    starts = matches(rows[:2])
    ends = matches(rows[-2:])
    if starts != [lo - 1] or len(ends) != 1 or not 2 <= ends[0] - starts[0] <= 256:
        return None
    assembled = "\n".join(base[: lo - 1] + rows + base[ends[0] + 2 :])
    return assembled if assembled != source and len(assembled.encode()) <= 2_000_000 else None


def compare(folder, path, pin, base, events):
    with tempfile.TemporaryDirectory(prefix="display-trace-") as tmp:
        repo = Path(tmp)
        for p, s in base.items():
            dest = repo / p
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(s.encode())
        git(repo, "init", "-q", "-b", "main")
        git(repo, "add", "--", *base)
        git(
            repo,
            "-c",
            "user.name=Example",
            "-c",
            "user.email=example@localhost",
            "commit",
            "-qm",
            "base",
        )
        spec = {
            "version": 1,
            "goal": "inventory only",
            "paths": pin["paths"],
            "checks": {"unused": ["false"]},
        }
        with Ledger(repo / ".mosaic", repo, spec) as ledger:
            summary = import_trace(ledger, "archive", path, fragments=True, excerpts=True)
            seen, found = set(), {}
            for snap in ledger.snapshots():
                if "lines" in snap.get("fragment", {}):
                    found[snap["label"]] = sha(projected(ledger, snap))
                else:
                    seen.update(sha({name: s}) for name, s in ledger.observation(snap).items())
            require(
                found == {e["label"]: e["projection"] for e in events}, "imported different display"
            )
            for e in events:
                e["additional"] = e["projection"] not in seen
            return {
                "complete": summary["accepted"],
                "partial": summary["fragments"],
                "rejected": len(summary["rejected"]),
                "versions": sorted(seen),
            }


def examine(folder, key, pin):
    path, data, base = sources(folder, key, pin)
    before = now()
    windows = []
    _mini(data, pin["paths"], excerpts=windows)
    events = []
    corrected = 0
    for label, (name, lo, hi), text in windows:
        raw = data["messages"][int(label[6:])]["extra"]["raw_output"]
        amended = text != raw
        if amended:
            require(raw.partition("\n")[2] == text, "modified body")
            corrected += 1
        expected = independently_splice(base.get(name), text, lo, hi)
        actual = None
        try:
            actual = project(base, {name: text}, {"lines": [lo, hi]})[name]
        except ValueError:
            pass
        require(actual == expected, "line reconstruction differs")
        if actual is not None:
            events.append(
                {
                    "label": label,
                    "path": name,
                    "lines": [lo, hi],
                    "corrected": amended,
                    "raw": sha(raw),
                    "projection": sha({name: actual}),
                }
            )
        elif not base:
            require(
                not text.endswith("\n") or text.count("\n") != hi - lo + 1, "missing pinned input"
            )
    compare_with = compare(folder, path, pin, base, events) if events else None
    return {
        "pin": sha(pin),
        "ranges": len(windows),
        "corrected": corrected,
        "events": events,
        "known": compare_with,
        "cost": elapsed(before),
    }


def report(rows):
    pins = read(PINS)
    require(rows.keys() == pins.keys() and len(rows) == 95, "case coverage")
    for group in ("python", "multilingual"):
        for supplementary in (False, True):
            totals = Counter()
            for key, item in rows.items():
                pin = pins[key]
                require(sha(pin) == item["pin"], "pin changed")
                if pin["stage"] != group:
                    continue
                eligible = [a for a in item["events"] if supplementary or not a["corrected"]]
                unique = {e["projection"] for e in eligible if e["additional"]}
                for e in eligible:
                    require(
                        e["additional"] == (e["projection"] not in item["known"]["versions"])
                        and e["path"] in pin["paths"],
                        "changed comparison",
                    )
                require(
                    len(eligible) <= item["ranges"] and 0 <= item["corrected"] <= item["ranges"],
                    "lost observation",
                )
                totals.update(
                    episodes=1,
                    ranges=item["ranges"],
                    stripped=item["corrected"] if supplementary else 0,
                    changed=len(eligible),
                    affected=int(bool(eligible)),
                    extra=len(unique),
                    added=int(bool(unique)),
                )
                if unique:
                    print(key, [e["label"] for e in eligible if e["additional"]])
            print(group, "with correction" if supplementary else "literal", dict(totals))
    print("cost", {k: sum(item["cost"][k] for item in rows.values()) for k in ("cpu", "wall")})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sources", type=Path)
    parser.add_argument("--file", type=Path, default=RESULTS)
    parser.add_argument("--pack", action="store_true")
    args = parser.parse_args()
    if args.pack and not args.sources:
        parser.error("packing needs --sources")
    rows = {} if args.pack else json.loads(gzip.decompress(args.file.read_bytes()))
    if args.sources:
        for key, pin in read(PINS).items():
            item = examine(args.sources, key, pin)
            if args.pack:
                rows[key] = item
            else:
                require({**item, "cost": None} == {**rows[key], "cost": None}, "screen changed")
    report(rows)
    if args.pack:
        with args.file.open("xb") as f:
            f.write(
                gzip.compress(
                    json.dumps(
                        rows, separators=(",", ":"), sort_keys=True, allow_nan=False
                    ).encode(),
                    mtime=0,
                )
            )
