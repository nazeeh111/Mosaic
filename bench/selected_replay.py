"""Check three reviewed source selections, exhaustive failure and one propagated fix."""

from __future__ import annotations

import argparse
import ast
import re
from collections import Counter
from pathlib import Path

from .evidence import read, require, sha
from .verify_fresh import PLANS, RESULTS, read_gz, write
from .worktree_replay import CASE

OUT = RESULTS / "selected.json.gz"
SEAL = "d42e8f4230f9e2e1d530bdc60e191d5a3309ca2725320051fe4eebad08126980"
PATH = "django/forms/formsets.py"
ARCHIVES = (
    "20240402_sweagent_claude3opus",
    "20240728_sweagent_gpt4o",
    "20241022_tools_claude-3-5-haiku",
)


def survey():
    """Read headers as data. Missing success labels can include setup failures."""
    from mosaic.rescue import _check_scope

    from .sources import manifest, read_predictions

    def excluded(path):
        try:
            _check_scope([path], "tests", None)
        except ValueError:
            return True
        return False

    counts = Counter()
    seen = set()
    samples = {}
    for source, rows, frequencies, results in read_predictions(manifest(expanded=True)):
        solved = set(results["resolved"])
        for key, patch in rows.items():
            counts["rows"] += 1
            if key in solved:
                continue
            counts["not_resolved"] += 1
            if not patch or not patch.strip() or frequencies[key] != 1:
                continue
            counts["with_text"] += 1
            paths = set(re.findall(r"^diff --git a/(\S+) b/\1\s*$", patch, re.MULTILINE))
            if not paths:
                continue
            counts["git"] += 1
            rejected = {p for p in paths if excluded(p)}
            if not rejected:
                continue
            counts["scope"] += 1
            if any(p.endswith(".py") for p in paths - rejected):
                counts["source"] += 1
                seen.add(key)
                if key == "django__django-" + CASE and PATH in paths:
                    samples[source] = patch.encode()
    require(tuple(samples) == ARCHIVES, "different archives")
    return {**counts, "tasks": len(seen)}, samples


def blind_control(base, programs):
    """Identify one sole keyword insertion. Repeat it at the other matching call."""
    options = []
    for tree in programs:
        text = tree[PATH]
        calls = [n for n in ast.walk(ast.parse(text)) if isinstance(n, ast.Call)]
        for src in calls:
            if (
                src.args
                or len(src.keywords) != 1
                or not isinstance(src.keywords[0].value, ast.Constant)
            ):
                continue
            keyword = ast.get_source_segment(text, src.keywords[0])
            if text.replace(keyword, "", 1) != base[PATH]:
                continue
            peers = [n for n in calls if n is not src and ast.dump(n.func) == ast.dump(src.func)]
            require(len(peers) == 1 and peers[0].args and not peers[0].keywords, "ambiguous peer")
            other = ast.get_source_segment(text, peers[0])
            require(text.count(other) == 1 and other.endswith(")"), "ambiguous call")
            replacement = other[:-1] + ", " + keyword + ")"
            options.append(sha({PATH: text.replace(other, replacement)}))
    require(len(options) == 1, "ambiguous control")
    return options[0]


def summarize(answer):
    from mosaic.audit import audit
    from mosaic.ledger import Ledger

    report = read(Path(answer["report"]))
    with Ledger(answer["state"]) as log:
        log.db.execute("PRAGMA query_only=1")
        require(audit(log, answer["report"])["decision_replay"], "audit")
        base = log.ws.base
        programs = [log.tree(s["tree"]) for s in report["snapshots"]]
    require(answer["selected_paths_only"] and answer["paths"] == [PATH], "scope")
    return {
        "runs": [s["run"] for s in report["snapshots"]],
        "trace": [[t["mask"], t["tree"], t["passed"]] for t in report["trace"]],
        "inputs": [sha(t) for t in programs],
        "blind": blind_control(base, programs),
        "status": answer["status"],
        "new": answer["new_over_failed_pool"],
        "cross": report.get("cross_run_required"),
        "confirm": [r["passed"] for r in report["confirmations"]],
        "tree": report["tree"],
        "patch": report["patch_sha256"],
        "decision": report["trace"][-1]["decision"],
        "seconds": answer["seconds"],
        "tests": answer["test_processes"],
        "test_seconds": report["cost"]["test_wall_seconds"],
        "model_calls": report["cost"]["recovery_model_calls"],
        "agent_usd": report["cost"]["total_agent_usd"],
    }


def check(row):
    prior = read_gz(RESULTS / "fresh-search.json.gz")[CASE]["public"]
    before, after = row["plain"], row["propagate"]
    for arm in (before, after):
        require(
            arm["runs"] == ["selected-patch-" + row["sources"][n] for n in ARCHIVES],
            "patch identity",
        )
        require(
            arm["inputs"] == [item[1] for item in arm["trace"][1:4]]
            and len(set(arm["inputs"])) == 3,
            "worker inputs",
        )
        require(
            arm["model_calls"] == 0
            and arm["agent_usd"] is None
            and arm["seconds"] >= arm["test_seconds"] > 0,
            "accounting",
        )
    table = before["trace"]
    require(
        [m for m, _, _ in sorted(table)] == list(range(8))
        and len({k for _, k, _ in table}) == 8
        and all(v != 31 for _, _, v in table),
        "incomplete negative table",
    )
    require(
        before["status"] == "exhausted" and before["tests"] == 11 and before["confirm"] == [15, 15],
        "earlier decision",
    )
    require(
        after["trace"][:4] == table[:4]
        and len(after["trace"]) == 5
        and after["trace"][-1] == [12, after["tree"], 31],
        "changed decision",
    )
    require(
        after["decision"]
        == {"arm": "repeat_keyword", "edit": 8, "gains": [16, 9], "sources": [4, 5]},
        "transfer",
    )
    require(
        after["tree"] == prior["methods"]["base"]["winner"] == before["blind"] == after["blind"]
        and after["tree"] not in {k for _, k, _ in table},
        "limited novelty",
    )
    require(
        after["tests"] == 8
        and after["status"] == "recovered"
        and after["confirm"] == [31, 31]
        and after["new"]
        and after["cross"] is False,
        "solution",
    )
    expected = [prior["base"], *after["inputs"], after["tree"], after["tree"]]
    for i, (tree, v) in enumerate(zip(expected, row["gate"], strict=True)):
        require(
            v["tree"] == tree
            and not v.get("error")
            and not v["skipped"]
            and v["seconds"] >= 0
            and v["cpu"] >= 0,
            "gate execution",
        )
        require(
            len(v["labels"]) == 75
            and set(v["labels"].values()) == set(PLANS[CASE]["names"])
            and v["passed"].keys() == v["labels"].keys(),
            "methods",
        )
        require(
            all(type(x) is bool for x in v["passed"].values())
            and all(v["passed"].values()) == (i >= 4),
            "gate verdict",
        )
        if i >= 4:
            require(v["patch"] == after["patch"], "new patch")
    print("Mapped passes", [sum(v["passed"].values()) for v in row["gate"]], "out of 75")


def replay(folder):
    from mosaic.ledger import Ledger
    from mosaic.rescue import rescue

    from .fresh_gate import checkout, methods, outcome
    from .worktree_replay import base_project

    counts, samples = survey()
    repo, source, base, _ = base_project(folder)
    require(source == PATH, "different file")
    files = []
    for name, raw in samples.items():
        file = folder / (name + ".patch")
        file.write_bytes(raw)
        files.append(file)
    result = {"survey": counts, "sources": {s: sha(p) for s, p in samples.items()}, "gate": []}
    for arm, budget in (("plain", 8), ("propagate", 1)):
        answer = rescue(
            folder / arm,
            repo,
            "HEAD",
            files,
            [],
            only=[PATH],
            budget=budget,
            propagate=arm == "propagate",
            timeout=360,
        )
        result[arm] = summarize(answer)
        print(arm, result[arm]["status"], flush=True)
    with Ledger(folder / "propagate") as log:
        trees = [base, *[log.tree(t) for t in result["propagate"]["inputs"]]]
        selected = log.ws.apply(Path(answer["patch"]).read_bytes())
    for tree in [*trees, selected, selected]:
        with checkout(CASE) as root:
            require(methods(CASE, root) == PLANS[CASE], "mapping")
            run = outcome(root, CASE, PLANS[CASE], base, tree)
            result["gate"].append({k: v for k, v in run.items() if k != "tail"})
    check(result)
    write(folder / OUT.name, result)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--replay", type=Path)
    p.add_argument("--screen", action="store_true")
    args = p.parse_args()
    if args.replay:
        replay(args.replay.resolve())
    else:
        published = read_gz(OUT)
        require(sha(published) == SEAL, "published measurements")
        if args.screen:
            counts, samples = survey()
            require(
                counts == published["survey"]
                and {s: sha(p) for s, p in samples.items()} == published["sources"],
                "headers",
            )
            print(counts)
        check(published)
