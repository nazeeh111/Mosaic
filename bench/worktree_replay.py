"""Reproduce a one-trial worktree recovery on three archived Django patches."""

from __future__ import annotations

import argparse
from pathlib import Path

from .evidence import read, require, sha
from .verify_fresh import PLANS, RESULTS, read_gz, verify_grade, write

CASE = "14608"
OUT = RESULTS / "worktrees.json.gz"


def check(row):
    public = read_gz(RESULTS / "fresh-search.json.gz")[CASE]
    data = public["public"]
    independent = read_gz(RESULTS / "fresh-grades.json.gz")[CASE]
    base = data["base"]
    plan = PLANS[CASE]
    a, b, c = data["inputs"]
    for k in (a, b, c):
        require(verify_grade(independent[k], plan) is False, "already accepted input")
    require(
        row["identity"] == sha(public)
        and row["before"] == row["after"]
        and row["views"]
        == [["staged", a], ["working", base], ["working", b], ["staged", c], ["working", base]],
        "different input or modified worktree",
    )
    require(
        row["model_calls"] == 0
        and row["agent_usd"] is None
        and row["test_processes"] == 7
        and row["discovery_processes"] == 1
        and row["seconds"] >= row["test_seconds"] > 0,
        "accounting",
    )
    trace = row["trace"]
    require(
        len(trace) == 5 and [t[0] for t in trace[:4]] == [base, a, b, c], "different trial budget"
    )
    for k, v in trace:
        require(v == data["measurements"][k]["bits"], "public outcome changed")
    require(row["confirmations"] == [trace[-1][1]] * 2, "missing public confirmation")
    if row["status"] == "budget":
        require(trace[-1][1] != 31 and not row["grades"], "miss")
        return False
    require(
        row["status"] == "recovered"
        and row["new"]
        and row["cross_run_required"]
        and trace[-1][0] == data["methods"]["base"]["winner"]
        and trace[-1][1] == 31
        and len(row["grades"]) == 2,
        "different nomination",
    )
    for g in row["grades"]:
        require(
            not g.get("error")
            and g["seconds"] >= 0
            and g["cpu"] >= 0
            and not g["failed"]
            and len(g["labels"]) == len(plan["names"]) == 75
            and set(g["labels"].values()) == set(plan["names"])
            and g["passed"].keys() == g["labels"].keys()
            and all(v is True for v in g["passed"].values())
            and g["tree"] == trace[-1][0]
            and g["patch"] == row["patch"]
            and not g["skipped"],
            "independent check",
        )
    return True


def receipt(ws, before, after, answer, grades):
    from mosaic.audit import audit
    from mosaic.ledger import Ledger

    path = Path(answer["report"])
    with Ledger(ws) as log:
        require(audit(log, path)["decision_replay"], "audit failed")
    r = read(path)
    return {
        "identity": sha(read_gz(RESULTS / "fresh-search.json.gz")[CASE]),
        "report": sha(r),
        "status": r["status"],
        "before": sha(before),
        "after": sha(after),
        "views": [[s["label"], s["tree"]] for s in r["snapshots"]],
        "trace": [[x["tree"], x["passed"]] for x in r["trace"]],
        "decision": r["trace"][-1]["decision"],
        "patch": r["patch_sha256"],
        "new": r.get("new_over_failed_pool"),
        "cross_run_required": r.get("cross_run_required"),
        "confirmations": [x["passed"] for x in r["confirmations"]],
        "seconds": answer["seconds"],
        "test_processes": r["cost"]["test_processes"],
        "discovery_processes": answer["discovery_processes"],
        "test_seconds": r["cost"]["test_wall_seconds"],
        "model_calls": r["cost"]["recovery_model_calls"],
        "agent_usd": r["cost"]["total_agent_usd"],
        "grades": [{k: v for k, v in g.items() if k != "tail"} for g in grades],
    }


def base_project(folder):
    """Pin the same five public assertions for either intake route."""
    from mosaic.workspace import git

    from .fresh_pool import DATA, HERE, TASKS, configure, load
    from .sources import prepare, unpack

    folder = folder.resolve()
    repo = folder / "repo"
    public = read_gz(RESULTS / "fresh-search.json.gz")[CASE]
    prepare(configure(), CASE)
    pool, base, inputs = load(CASE)
    require(
        pool == public["identity"]["pool"] and list(inputs) == public["public"]["inputs"],
        "different pool",
    )
    folder.mkdir(parents=True)
    unpack(CASE, repo, include_tests=False)
    source = next(iter(base))
    require((repo / source).read_bytes().decode() == base[source], "base drift")
    (repo / "tests").mkdir(exist_ok=True)
    # Expose exactly the existing five public checks to unittest.
    suite = f"""import unittest
from frozen import run
results=run({CASE!r},{str(DATA / "deps")!r})["checks"]
class Product(unittest.TestCase):
"""
    for name in public["public"]["names"]:
        suite += f"    def test_{name}(self): self.assertTrue(results[{name!r}])\n"
    (repo / "tests/test_fields.py").write_text(suite)
    (repo / "frozen.py").write_bytes((HERE / "fresh_checks.py").read_bytes())
    git(repo, "init", "-q", "-b", "main")
    git(repo, "add", "-f", "--", "django", "frozen.py", "tests/test_fields.py")
    git(
        repo,
        "-c",
        "user.name=Demo",
        "-c",
        "user.email=demo@localhost",
        "commit",
        "-qm",
        TASKS[CASE]["base"],
    )
    return repo, source, base, inputs


def replay(folder):
    from mosaic.rescue import rescue
    from mosaic.workspace import Workspace, git, resolve

    from .fresh_gate import checkout, methods, outcome

    folder = folder.resolve()
    state = folder / "state"
    repo, source, base, inputs = base_project(folder)
    workers = []
    for j, tree in enumerate(inputs.values()):
        w = folder / f"agent-{j}"
        git(repo, "worktree", "add", "-q", "--detach", str(w), "HEAD")
        (w / source).write_bytes(tree[source].encode())
        if j != 1:
            git(w, "add", "--", source)
            (w / source).write_bytes(base[source].encode())
        workers.append(w)

    def marks():
        result = []
        for w in [repo, *workers]:
            path = Path(
                git(w, "rev-parse", "--path-format=absolute", "--git-path", "index")
                .decode()
                .strip()
            )
            result.append(
                [resolve(w, "HEAD"), sha(path.read_bytes()), sha((w / source).read_bytes())]
            )
        return result

    before = marks()
    answer = rescue(state, repo, "HEAD", [], [], timeout=240, budget=1, worktrees=workers)
    after = marks()
    require(before == after, "worktree changed")
    grades = []
    if "patch" in answer:
        ws = Workspace(
            repo,
            state,
            "HEAD",
            {
                "version": 1,
                "goal": "decode",
                "paths": [source],
                "support": [],
                "checks": {"unused": ["unused"]},
            },
        )
        tree = ws.apply(Path(answer["patch"]).read_bytes())
        for _ in range(2):
            with checkout(CASE) as root:
                require(methods(CASE, root) == PLANS[CASE], "test mapping")
                grades.append(outcome(root, CASE, PLANS[CASE], base, tree))
    reply = receipt(state, before, after, answer, grades)
    write(folder / "receipt.json.gz", reply)
    require(check(reply), "no solution")
    print(reply["status"], reply["seconds"], len(grades[0]["passed"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", type=Path, help="new directory for a full live run")
    args = parser.parse_args()
    if args.replay:
        replay(args.replay)
    else:
        data = read_gz(OUT)
        require(not check(data["earlier"]) and check(data["compact"]), "decisions changed")
        print("Earlier miss, three unsuccessful inputs, two confirmations on 75 methods")


if __name__ == "__main__":
    main()
