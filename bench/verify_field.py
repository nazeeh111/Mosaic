"""Check installed runs against the frozen panel and reconstruct every source from whole lines."""

from __future__ import annotations

import argparse
import gzip
import itertools
import json
import math
import re
from collections import Counter
from pathlib import Path

from .evidence import read, require, sha
from .verify_distance import FILE, PUBLIC, cost, integrity, powers

HERE = Path(__file__).resolve().parent
RECEIPT = FILE.with_name("field.json.gz")
SELECTION = {
    "batches": (27815, 8, "more_itertools/more.py"),
    "size": (27819, 70, "src/humanize/filesize.py"),
    "easter": (27805, 163, "src/dateutil/easter.py"),
}
METHODS = ("distance", "adaptive", "additive")
WORKERS = [f"worker-{i}" for i in range(4)]


def collect(folder, results):
    data = {}
    for name in SELECTION:
        setup = read(folder / name / "prepared.json")
        data[name] = {"setup": setup, "runs": {}}
        for method in METHODS:
            path = results / name / method
            entry = read(path / "outcome.json")
            audit = read(path / "audit.out")
            report = read(path / "state/results" / audit["id"] / "report.json")
            require(
                entry["report"] == sha(report)
                and audit["id"] == entry["report"][:20]
                and audit["consistent"]
                and audit["decision_replay"]
                and report["budget"] == 8
                and report["seed"] == setup["seed"]
                and report["task"] == audit["task"]
                and report["status"] == audit["status"] == entry["status"]
                and report["winner"] == entry["winner"]
                and not report["reduce"]
                and report["method"] == ("adaptive" if method == "distance" else method)
                and ("distance_version" in report) == (method == "distance"),
                "audit or settings",
            )
            require(
                entry["costs"] == read(path / "costs.json")
                and entry["calls"] == report["cost"]["recovery_model_calls"]
                and entry["usd"] == report["cost"]["total_agent_usd"]
                and entry["commands"] == report["cost"]["test_processes"]
                and entry["first"] == report["first_hit"],
                "cost checkpoint changed",
            )
            require(
                entry["trace"] == [[r["mask"], r["passed"]] for r in report["trace"]]
                and entry["history"] == [[r["run"], r["mask"]] for r in report["snapshots"]],
                "trace changed",
            )
            require(
                all(
                    not r["cached"] and r["error"] is None and not r.get("unknown")
                    for r in report["trace"] + report["confirmations"]
                ),
                "incomplete public measurement",
            )
            for worker, tip in setup["branches"].items():
                branch = read(path / (worker + ".out"))
                ids = branch["commits"]
                actual = [s for s in report["snapshots"] if s["run"] == worker]
                require(
                    branch["base"] == report["base"]
                    and len(ids) == 6
                    and ids[-1] == tip
                    and [s["label"] for s in actual]
                    == ["git-" + c for c in ids[:-1]] + ["terminal"]
                    and actual[-1]["tree"] == branch["terminal"],
                    "Git import",
                )
            trees = {str(r["mask"]): r["tree"] for r in report["trace"]}
            require(
                all(trees[str(s["mask"])] == s["tree"] for s in report["snapshots"]),
                "unmeasured worker",
            )
            choice = (
                report["winner"] if report["winner"] is not None else report["residual"]["witness"]
            )
            require(
                len(report["confirmations"]) == 2
                and all(
                    r["tree"] == report["tree"] and r["passed"] == dict(entry["trace"])[choice]
                    for r in report["confirmations"]
                ),
                "confirmation",
            )
            entry.update(
                trees=trees, tree=report["tree"], task=report["task"], patch=report["patch_sha256"]
            )
            if entry["winner"] is not None:
                require(
                    entry["acceptance"] == read(path / "acceptance.out")
                    and entry["donors"] == report["donors"],
                    "gate changed",
                )
                require(
                    sha((path / "state/results" / audit["id"] / "solution.patch").read_bytes())
                    == entry["patch"],
                    "patch drift",
                )
            else:
                card = read(path / "reproduce.out")
                require(
                    card["report"] == audit["id"]
                    and card["status"] == "reproduced"
                    and card["tree"] == report["tree"]
                    and card["test_processes"] == 1
                    and card["recovery_model_calls"] == 0
                    and card["checks"] == report["confirmations"][-1]["checks"],
                    "witness did not reproduce",
                )
                entry["witness"] = report["residual"]["witness"]
            data[name]["runs"][method] = entry
    return data


def replay(name, setup, runs):
    from .kernels import MANIFEST, Kernel, walk
    from .sources import DATA
    from .verify_experience import regenerate, score

    k = Kernel(name)
    seed, _, path = SELECTION[name]
    source = (DATA / "kernels" / read(MANIFEST)[name]["file"]).read_bytes()
    require(
        sha(source) == setup["source"] and source.count(k.text.encode()) == 1, "different function"
    )
    base, originals, render, _ = regenerate(k, seed)
    inverse = {render(m): m for m in originals}
    history = [
        [worker, inverse[t]]
        for i, worker in enumerate(WORKERS)
        for t in walk(base, k.sites, i, seed, k.measure)
    ]
    memo = {}
    for row in runs.values():
        require(row["history"] == history, "different worker path")
        for m, value in row["trace"]:
            if m not in memo:
                code = render(m)
                full = source.replace(k.text.encode(), code.encode())
                memo[m] = (sha({path: full.decode()}), sha(full), score(code, k))
            tree, file, (public, private) = memo[m]
            require(tree == row["trees"][str(m)] and public == value, "source or test drift")
            if not m:
                require(file == setup["base"], "base changed")
            if m == row["winner"]:
                require(file == setup["source"] and private, "independent answer failure")
    return len(memo)


def winner(entry, pool):
    mask = entry["winner"]
    donors = {str(b): sorted({run for run, m in entry["history"] if m & b}) for b in powers(mask)}
    require(entry["donors"] == donors, "wrong edit sources")
    covers = []
    for n in range(len(WORKERS) + 1):
        for group in itertools.combinations(WORKERS, n):
            union = 0
            for run, available in entry["history"]:
                if run in group:
                    union |= available
            if union & mask == mask:
                covers.append(n)
    require(
        min(covers) == entry["minimum_runs"] and (min(covers) > 1) == entry["cross_run_required"],
        "wrong minimum contributors",
    )
    gate = entry["acceptance"]
    require(
        gate["task"] == entry["task"]
        and gate["report"] == entry["report"]
        and gate["passed"]
        and gate["new_over_failed_pool"]
        and gate["status"] == "passed",
        "invalid acceptance",
    )
    require(
        entry["tree"] == entry["trees"][str(mask)] and entry["tree"] not in pool and entry["exact"],
        "input selected or different answer",
    )
    require(
        gate["base"]["tree"] == entry["trees"]["0"]
        and sorted(pool) == [r["tree"] for r in gate["inputs"]],
        "incomplete input controls",
    )
    require(
        len(gate["confirmations"]) == 2
        and all(r["tree"] == entry["tree"] for r in gate["confirmations"]),
        "bad gate repeats",
    )
    for expected, rows in [(False, [gate["base"], *gate["inputs"]]), (True, gate["confirmations"])]:
        for r in rows:
            require(
                r["error"] is None
                and set(r["checks"]) == {"differential", "upstream"}
                and all(type(x) is bool for x in r["checks"].values())
                and all(r["checks"].values()) == expected
                and r["passed"] is expected
                and math.isfinite(r["seconds"])
                and r["seconds"] >= 0,
                "unverified control",
            )
    return len(pool) + 3


def verify(data, live=False):
    panel = {(r["name"], r["seed"]): r for r in json.loads(gzip.decompress(FILE.read_bytes()))[1]}
    require(set(data) == set(SELECTION), "missing case")
    source_pins = read(HERE / "kernels.json")
    totals = {m: Counter() for m in METHODS}
    replays = 0
    for name, (seed, count, _) in SELECTION.items():
        original = panel[name, seed]
        integrity(original)
        require(not original["passing"], "passing pool")
        setup, runs = data[name]["setup"], data[name]["runs"]
        require(
            set(runs) == set(METHODS)
            and setup["seed"] == seed
            and setup["source"] == source_pins[name]["sha256"]
            and setup["native_tests"] == count
            and sorted(setup["branches"]) == WORKERS
            and setup["fixture"] == sha((HERE / "fixtures/field_checks.py").read_bytes()),
            "setup",
        )
        history = runs["distance"]["history"]
        require(
            [r for r, m in history] == [w for w in WORKERS for _ in range(6)], "incomplete branches"
        )
        observed = {}
        common = sum(
            (cost(setup[k]) for k in ["generation", "recording", "calibration"]), Counter()
        )
        for method in METHODS:
            trial = original["methods"][method]
            row = runs[method]
            require(
                row["case"] == name
                and row["method"] == method
                and row["seed"] == seed
                and row["history"] == history,
                "assignment",
            )
            require(
                row["trace"] == trial["trace"]
                and row["first"] == trial["first"]
                and row["winner"] == trial["answer"]
                and row["calls"] == row["usd"] == 0
                and row["commands"] == len(row["trace"]) + 2,
                "decision or cost",
            )
            require(
                all(
                    re.fullmatch("[0-9a-f]{64}", v)
                    for v in [row["task"], row["report"], row["patch"], *row["trees"].values()]
                ),
                "identifier",
            )
            require(
                list(dict.fromkeys([0, *(m for _, m in history)]))
                == [m for m, _ in original["methods"]["select"]["trace"]]
                and set(row["trees"]) == {str(m) for m, v in row["trace"]},
                "pool drift",
            )
            for m, t in row["trees"].items():
                require(observed.setdefault(m, t) == t, "inconsistent tree index")
            pool = {row["trees"][str(m)] for _, m in history}
            new = trial["novel"]
            require(
                len(pool) == original["inputs"]
                and row["status"] == ("recovered" if new else "budget"),
                "different verdict",
            )
            if new:
                extra = winner(row, pool)
            else:
                best = min(row["trace"], key=lambda t: (-t[1].bit_count(), t[0].bit_count(), t[0]))
                require(
                    row["scope"] == "observed"
                    and row["witness"] == best[0]
                    and row["tree"] == row["trees"][str(best[0])]
                    and row["missing"]
                    == [str(i) for i in range(48) if (PUBLIC ^ best[1]) & (1 << i)],
                    "bad residual",
                )
                extra = 1
            require(
                set(row["costs"])
                == {"init", "recover", "audit", "acceptance" if new else "reproduce", *WORKERS},
                "missing charges",
            )
            charges = sum((cost(t) for t in row["costs"].values()), common)
            charges.update(
                solved=int(new),
                miss=int(not new),
                public=row["commands"],
                additional=extra,
                search=row["costs"]["recover"]["wall"],
            )
            totals[method].update(charges)
            print(
                name,
                method,
                row["first"],
                row.get("minimum_runs"),
                row["commands"],
                extra,
                round(charges["cpu"], 3),
                round(charges["wall"], 2),
            )
        require(len(set(observed.values())) == len(observed), "tree alias")
        if live:
            replays += replay(name, setup, runs)
    for arm, total in totals.items():
        print(arm, dict(total))
    if live:
        print("reconstructed programs", replays)
    return totals


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", type=Path, help="prepared field directory")
    parser.add_argument("--results", type=Path, help="alternate results directory")
    parser.add_argument("--file", type=Path, default=RECEIPT)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    if args.pack:
        data = collect(args.pack, args.results or args.pack)
    else:
        data = json.loads(gzip.decompress(args.file.read_bytes()))
    verify(data, args.live)
    if args.pack:
        raw = json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
        require(
            not any(p in raw for p in (b"/Users/", b"/home/", b"argv", b"command_line")),
            "private record",
        )
        with args.file.open("xb") as dest:
            dest.write(gzip.compress(raw, mtime=0))
