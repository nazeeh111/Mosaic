"""Compare actual rescue traces with a pre-existing, separately measured trial."""

from __future__ import annotations

import argparse
from pathlib import Path

from .evidence import read, require, sha
from .verify_fresh import RESULTS, read_gz, write
from .verify_locating import PUBLIC, SEAL
from .verify_separation import timing

FILE = RESULTS / "history-replay.json.gz"
COLLECT = ("old", "new", "new-b", "old-b", "final")
# Expected number of new proposals, distinct checks served by the cache,
# fresh test processes and the position of the first new passing proposal.
RUNS = {
    "long/live": (24, 0, 204, 24),
    "long/reuse": (0, 178, 3, 0),
    "pause/eight": (8, 0, 188, None),
    "pause/sixteen": (16, 184, 19, None),
    "pause/corrected": (16, 196, 19, 5),
    "resumed/eight": (8, 0, 188, None),
    "resumed/sixteen": (16, 185, 19, 16),
}


def pack(root):
    fixtures = {d: read(root / d / "fixture.json") for d in ("long", "pause", "resumed")}
    imports = {k: read(root / "long" / (k + ".json")) for k in COLLECT}
    trials = {}
    for name in RUNS:
        folder = root / name.split("/")[0]
        item = read(root / (name + ".json"))
        reports = (read(p) for p in (folder / "state/results").glob("*/report.json"))
        (report,) = (
            r for r in reports if [[t["tree"], t["passed"]] for t in r["trace"]] == item["trace"]
        )
        require(
            report["cost"] == item["receipt"]["cost"] and len(report["snapshots"]) == 216,
            "report mismatch",
        )
        require(not item.get("patch") or item["patch"] == report["patch_sha256"], "changed patch")
        trials[name] = {
            **item,
            "version": report["separation_version"],
            "first": report["first_hit"],
            "roles": [[r["role"], r["cached"]] for r in report["trace"]],
        }
    return {"imports": imports, "fixtures": fixtures, "trials": trials}


def verify(data):
    record = read_gz(PUBLIC)
    require(sha(record) == SEAL, "changed prior record")
    prior = record["rows"]["fresh-384011"]
    original = prior["inputs"]
    stream = prior["arms"]["automatic"]["trials"]
    winner = prior["arms"]["automatic"]["winner"]
    fixtures, imports, trials = data["fixtures"], data["imports"], data["trials"]
    require(
        set(fixtures) == {"long", "pause", "resumed"}
        and set(imports) == set(COLLECT)
        and set(trials) == set(RUNS),
        "incomplete study",
    )
    for pin in fixtures.values():
        require(pin["input"] == sha(prior) and pin["steps"] == 216, "fixture")
        timing(pin["generation"])
        for k in ("base", "tips", "tests", "seed"):
            require(pin[k] == fixtures["long"][k], "different fixtures")
    for name, r in imports.items():
        timing(r["cost"])
        require(
            r["count"] == 216
            and r["visits"] == prior["visits"]
            and r["receipt"] == imports["old"]["receipt"],
            "branch drift",
        )
        require(r["calls"] == (875 if name.startswith("old") else 17), "import cost")
    for name, (attempts, cached, tests, first) in RUNS.items():
        run = trials[name]
        info = run["receipt"]
        bill = info["cost"]
        rows = run["trace"]
        require(
            timing(run["cost"])["seconds"] >= info["seconds"] >= bill["test_wall_seconds"] >= 0,
            "clock",
        )
        require(
            bill["test_processes"] == tests
            and bill["cache_hits"] == cached
            and bill["recovery_model_calls"] == 0
            and info["attempts"] == attempts
            and info["snapshots"] == 216
            and info["added"] == (216 if not cached else 0),
            "charges",
        )
        expected_version = 3 if name.startswith("resumed/") or name == "pause/corrected" else 2
        require(run["version"] == expected_version and run["first"] == first, "policy")
        ids = [h for h, _ in rows]
        require(ids[: len(original)] == original and len(set(ids)) == len(ids), "input order")
        require(
            len(rows) == len(run["roles"]) and sum(c for _, c in run["roles"]) == cached, "cache"
        )
        search = []
        new = 0
        hits = []
        for (key, value), (role, reused) in zip(rows, run["roles"], strict=True):
            if key in prior["programs"]:
                require(value == prior["programs"][key]["score"], "inconsistent result")
            if role == "search":
                search.append(key)
            if not reused and role in ("search", "reduce"):
                new += 1
            if value == 1023:
                hits.append((key, new))
        require(
            new == attempts and hits == ([] if first is None else [(winner, first)]), "first pass"
        )
        require(len(rows) - cached + 2 == tests, "process count")
        if name == "pause/sixteen":
            require(search[:6] == stream[:6] and search[6] != stream[6], "expected divergence")
        elif name == "long/reuse":
            require(search == [] and ids == original + [winner], "retained answer")
        else:
            require(search == stream[: 8 if name.endswith("/eight") else 24], "search drift")
        if first is not None:
            require(
                info["status"] == "recovered"
                and run["patch"] == trials["long/live"]["patch"]
                and run["confirmed"] == 2,
                "solution",
            )
        else:
            require(info["status"] == "budget" and "patch" not in run, "lost miss")
    return data


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pack", type=Path)
    a = p.parse_args()
    if a.pack:
        write(FILE, verify(pack(a.pack)))
    data = verify(read_gz(FILE))
    require(
        sha(data) == "746b3d2a3713b7af0d3334f432d8d8ff5f9dd7be1a54f925f8f5ac602dcd1825",
        "history digest",
    )
    print(sha(data))
    for k in COLLECT:
        r = data["imports"][k]
        print(k, r["calls"], r["cost"])
    for k in RUNS:
        r = data["trials"][k]
        print(k, r["receipt"]["status"], r["first"], r["cost"])


if __name__ == "__main__":
    main()
