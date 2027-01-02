"""Recover reviewed Git attempts against the committed tests in a single invocation."""

from __future__ import annotations

import fnmatch
import shlex
import tempfile
import time
from pathlib import Path

from .audit import audit
from .control import drive, validate_plan
from .engine import recover
from .execution import discover
from .history import branch_blobs, branch_updates, walk_branch
from .ledger import Ledger
from .workspace import MAX_TOTAL, Workspace, digest, git, path_ok, resolve
from .worktrees import Worktree

GOAL = "Restore the failing committed tests without losing existing passes."


def _paths(raw):
    if not raw:
        raise ValueError("empty patch")
    with tempfile.TemporaryDirectory(prefix="mosaic-scope-") as temp:
        stat = git(temp, "apply", "--numstat", "--no-index", "-z", "-", data=raw)
    records = [s.split(b"\t", 2) for s in stat.split(b"\0") if s]
    if not records or any(len(s) != 3 or b"-" in s[:2] for s in records):
        raise ValueError("expected an ordinary text patch")
    return {s[2].decode() for s in records}


def _check_scope(paths, start, pattern):
    if not paths:
        raise ValueError("no changed files")
    for path in sorted(paths):
        if not path_ok(path):
            raise ValueError(f"invalid editable path {path!r}")
        name = Path(path).name.casefold()
        inside = start != "." and (
            path == start or path.casefold().startswith(start.casefold() + "/")
        )
        if (
            inside
            or name in {"conftest.py", "pytest.ini", "pyproject.toml", "tox.ini", "setup.cfg"}
            or any(
                fnmatch.fnmatchcase(name, p)
                for p in ("test*.py", "*_test.py", (pattern or "test*.py").casefold())
            )
        ):
            raise ValueError(
                f"keep the committed test runner and tests fixed: {path}. Use source-only patches or an explicit Mosaic task."
            )


def prepare(
    repo, base, patches, branches, start, pattern, *, worktrees=(), previous=(), paths=(), only=()
):
    scope = set(only)
    if scope:
        _check_scope(scope, start, pattern)
        if paths or (previous and set(previous) != scope):
            raise ValueError("use the same --only paths throughout a task, without --path")
    files = scope.copy() if scope else set(previous) | set(paths)
    data = []
    chains = []
    if not patches and not branches and not worktrees and not files:
        raise ValueError("supply at least one patch file, --branch REV or --worktree DIR")
    views = [Worktree.inspect(p, base, scope=scope) for p in dict.fromkeys(worktrees)]
    for view in views:
        files.update(view.paths())
    size = 0
    for file in patches:
        if not file.is_file():
            raise ValueError(f"not a patch file: {file}")
        size += file.stat().st_size
        if size > MAX_TOTAL:
            raise ValueError("patch inputs exceed 256 MB")
        raw = file.read_bytes()
        if not scope:
            files.update(_paths(raw))
        data.append((file.name, raw))
    for ref in branches:
        chain = branch_updates(repo, base, ref, scope or None)
        if scope and not any(chain.values()):
            raise ValueError(f"no selected changes on branch: {ref}")
        files.update(p for step in chain.values() for p in step)
        chains.append(chain)
    _check_scope(files, start, pattern)
    if scope and scope != files:
        raise ValueError("input escaped the selected file set")
    if not patches and not branches and not views:
        return sorted(files), []
    paths = sorted(files)
    # Decode every input before creating or appending to the user's ledger.
    spec = {
        "version": 1,
        "goal": GOAL,
        "paths": paths,
        "support": [],
        "checks": {"plan": ["unused"]},
    }
    with tempfile.TemporaryDirectory(prefix="mosaic-preflight-") as folder:
        state = Path(folder)
        ws = Workspace(repo, state, base, spec)
        snapshots = []
        distinct = {}
        retained = 0

        def remember(run, label, tree):
            nonlocal retained
            key = digest(tree)
            if key not in distinct:
                retained += sum(len((value or "").encode()) for value in tree.values())
                if retained > MAX_TOTAL:
                    raise ValueError("distinct rescue inputs exceed 256 MB")
                distinct[key] = tree
            snapshots.append(("selected-" + run if scope else run, label, distinct[key], None))

        for name, raw in data:
            tree = ws.apply(raw, only=bool(scope))
            if tree == ws.base:
                raise ValueError(f"patch left the base unchanged: {name}")
            remember("patch-" + digest(raw), name, tree)
        versions = branch_blobs(repo, chains)
        for chain in chains:
            run = "branch-" + next(reversed(chain))
            for commit, tree in walk_branch(ws.base, chain, versions):
                remember(run, "git-" + commit, tree)
        for view in views:
            for run, label, tree in view.read(ws.base):
                remember(run, label, tree)
    return paths, snapshots


def rescue(
    state,
    repo,
    base,
    patches,
    branches,
    *,
    runner="unittest",
    start="tests",
    pattern=None,
    timeout=60,
    budget=None,
    quick=False,
    coverage=False,
    worktrees=(),
    plan=None,
    paths=(),
    only=(),
    propagate=False,
    source_errors=False,
    by_call=False,
    preserve=False,
    compose=False,
):
    if plan is not None:
        if compose:
            plan = {**plan, "compose": True}
        compose = plan.get("compose", False)
    if preserve and (
        by_call
        or quick
        or compose
        or coverage
        or propagate
        or plan
        and (plan.get("coverage") or plan.get("propagate"))
    ):
        raise ValueError("use --preserve as a separate search without other search modes")
    if compose and quick:
        raise ValueError("check all versions with --compose or sample the history with --quick")
    if quick and plan is not None:
        raise ValueError("fully check attempts before dispatching a worker, omit --quick")
    if quick and coverage:
        raise ValueError("choose quick search or coverage tracing")
    if budget is not None and budget < 0:
        raise ValueError("budget must be nonnegative")
    begin = time.monotonic()
    root = Path(git(repo, "rev-parse", "--show-toplevel").decode().strip()).resolve()
    revision = resolve(root, base)
    previous = ()
    goal = GOAL + " Evaluate only the selected files of each attempt on the base." if only else GOAL
    existing = (state / "mosaic.sqlite3").exists()
    if existing:
        with Ledger(state) as prior:
            if (
                prior.ws.repo != root
                or prior.ws.revision != revision
                or prior.ws.spec.get("goal") != goal
            ):
                raise ValueError(
                    "different task in this ledger. Use --state with a fresh directory."
                )
            if worktrees or plan is not None:
                previous = list(prior.ws.base)
    paths, snaps = prepare(
        root,
        revision,
        patches,
        branches,
        start,
        pattern,
        worktrees=worktrees,
        previous=previous,
        paths=paths,
        only=only,
    )
    discovery = time.monotonic()
    task = discover(
        root,
        revision,
        paths,
        goal,
        start,
        pattern,
        timeout,
        runner=runner,
        source_errors=source_errors,
    )
    discovery_seconds = time.monotonic() - discovery
    if plan is not None:
        validate_plan(plan, task["probe"]["names"])
        if propagate:
            plan = {**plan, "propagate": True}
    kwargs = {} if existing else {"repo": root, "spec": task, "revision": revision}
    with Ledger(state, **kwargs) as ledger:
        if ledger.ws.repo != root or ledger.ws.revision != revision or ledger.ws.spec != task:
            raise ValueError(
                "the checks or editable files changed. Use --state with a fresh directory."
            )
        if key := ledger.latest():
            audit(ledger, ledger.state / "results" / key / "report.json")
        before = len(ledger.snapshots())
        ledger.record_many(snaps)
        dispatch = None
        if plan is not None:
            dispatch = drive(
                ledger,
                plan,
                method="preserve" if preserve else "adaptive" if compose else "separate",
                search_budget=budget,
                coverage=coverage,
            )
            directory = Path(dispatch["history"][-1]["result"])
            report = ledger.report(directory.name)
        else:
            report, directory = recover(
                ledger,
                budget=(8 if preserve else 24) if budget is None else budget,
                method="preserve"
                if preserve
                else "quick"
                if quick
                else "adaptive"
                if compose
                else "separate",
                compose=compose,
                reuse=True,
                repeat=2,
                coverage=coverage,
                propagate=propagate,
            )
        captured = len(ledger.snapshots())
        path = directory / "report.json"
        receipt = audit(ledger, path)
        if not receipt["consistent"] or not receipt["decision_replay"]:
            raise ValueError("could not replay the search")
        status = report["status"]
        result = {
            "status": status,
            "state": str(ledger.state),
            "report": str(path),
            "base": revision,
            "paths": paths,
            "checks": len(ledger.ws.names),
            "snapshots": captured,
            "added": captured - before,
            "attempts": report["attempts"],
            "first_hit": report.get("first_hit"),
            "new_over_failed_pool": report.get("new_over_failed_pool"),
            "audited": True,
            "cost": report["cost"],
            "discovery_seconds": discovery_seconds,
            "discovery_processes": 1,
            "seconds": time.monotonic() - begin,
        }
        if info := report.get("preservation"):
            result["preservation"] = info
            if info.get("blocked") and report.get("tree") == info["programs"][1]:
                result["shared_contexts"] = info["blocked"]
            if report["winner"] is not None:
                chosen = next(r for r in report["trace"] if r["tree"] == report["tree"])
                from .preservation import tied

                result["repair"] = decision = chosen["decision"]
                if rivals := tied(info, decision):
                    result["other_conditions"] = rivals
                    if "." not in decision["owner"]:
                        result["challenge"] = [
                            "mosaic",
                            "--state",
                            str(ledger.state),
                            "challenge",
                            str(path),
                            "--explore",
                            str(len(rivals)),
                            "--call",
                            decision["path"] + ":" + decision["owner"],
                        ]
        if skipped := report.get("syntax_screen", {}).get("skipped"):
            result["syntax_skips"] = len(skipped)
        if only:
            result["selected_paths_only"] = True
        if "after_handoff" in receipt:
            result["after_handoff"] = receipt["after_handoff"]
        if dispatch:
            result["team"] = dispatch
            invocation = dispatch["invocation"]
            result["test_processes"] = 1 + invocation["test_processes"]
            result["attempts"] = invocation["attempts"]
            result["final_first_hit"] = result.pop("first_hit")
        else:
            result["test_processes"] = 1 + report["cost"]["test_processes"]
        if worktrees:
            result["worktrees"] = [
                {
                    "id": run,
                    "commits": sum(
                        r == run and label.startswith("git-") for r, label, _, _ in snaps
                    ),
                    **{
                        label: digest(tree)
                        for r, label, tree, _ in snaps
                        if r == run and label in ("staged", "working")
                    },
                }
                for run in dict.fromkeys(
                    ("selected-worktree-" if only else "worktree-") + digest(str(p.resolve()))
                    for p in worktrees
                )
            ]
        if report["winner"] is not None:
            result["patch"] = str(directory / "solution.patch")
        elif by_call and status in ("budget", "exhausted", "no_proposal", "time_limit"):
            from .call_repair import repair

            branch = repair(ledger, None)
            extra = branch["cost"]
            result.update(
                search_report=result["report"],
                search_status=status,
                report=branch["receipt"],
                branch=branch,
                status="recovered" if "patch" in branch else branch["status"],
                attempts=report["attempts"] + branch["trials"],
                test_processes=result["test_processes"] + extra["processes"],
                seconds=time.monotonic() - begin,
            )
            result["cost"] = {
                **result["cost"],
                "test_processes": report["cost"]["test_processes"] + extra["processes"],
                "test_wall_seconds": report["cost"]["test_wall_seconds"]
                + extra["measured_seconds"],
            }
            if "patch" in branch:
                result["patch"] = branch["patch"]
                result["first_hit"] = None if branch.get("reused") else result["attempts"]
                result["new_over_failed_pool"] = branch["new_over_failed_pool"]
            else:
                job = branch["decisions"][-1]["specialist"]
                result.update(
                    next=branch["next"], check=branch["check"], missing=job["fix"], scope="branch"
                )
        elif (directory / "next.json").is_file():
            result.update(
                next=str(directory / "next.json"),
                missing=report["residual"]["missing"],
                scope=report["residual"]["scope"],
            )
            witness = next(r for r in reversed(report["trace"]) if r["tree"] == report["tree"])
            if "source_errors" in witness:
                result["source_errors"] = witness["source_errors"]
            if "progress" in report["residual"]:
                result["progress"] = report["residual"]["progress"]
            if "scope_certificate" in report:
                result["scope_certificate"] = report["scope_certificate"]
        elif (directory / "recheck.json").is_file():
            result["recheck"] = str(directory / "recheck.json")
        return result


def describe(row):
    status = row["status"].replace("_", " ").capitalize()
    if row["status"] == "no_proposal" and row["attempts"]:
        status = "No further proposals"
    lines = [
        f"{status} · {row['checks']} checks · {row['snapshots']} snapshots · {row['attempts']} new trials"
    ]
    if row.get("selected_paths_only"):
        lines.append("Testing only the selected files from each attempt on the base.")
        lines.extend("  " + path for path in row["paths"])
    if team := row.get("team"):
        cost = team["invocation"]
        price = "unpriced" if cost["agent_usd"] is None else f"${cost['agent_usd']:.4f}"
        count = (
            str(row["test_processes"])
            if cost["test_cost_complete"]
            else f"at least {row['test_processes']}"
        )
        lines.append(
            f"{cost['launches']} worker launches ({price}) · {count} test processes · {row['seconds']:.1f} s"
        )
    for i, work in enumerate(row.get("worktrees", []), 1):
        versions = [f"{work['commits']} commits"] if work["commits"] else []
        versions.extend(name for name in ("staged", "working") if name in work)
        lines.append(f"Worktree {i} · " + (", ".join(versions) or "no changes"))
    if info := row.get("preservation"):
        if info.get("reset_to_base"):
            lines.append(
                "Dropped unfinished file edits in generated trials · "
                + ", ".join(info["reset_to_base"])
            )
        if decision := row.get("repair"):
            for d in decision.get("members", [decision]):
                lines.append(f"Changed {d['path']} · {d['kind']}")
                if d.get("guard"):
                    lines.append("Keep the submitted operation when " + d["guard"])
            if other := row.get("other_conditions"):
                lines.append("The trace also fits " + ", ".join(other) + ".")
                if row.get("challenge"):
                    lines.extend(
                        [
                            "Test these alternatives and look for a disagreement.",
                            shlex.join(row["challenge"]),
                        ]
                    )
        elif row.get("shared_contexts"):
            first = row["shared_contexts"][0]
            if first["shared_with"]:
                lines.append(
                    f"{first['failure']} shares every observed context with passing checks."
                )
            else:
                lines.append(f"{first['failure']} never reached a usable location.")
        elif info.get("reason"):
            lines.append(info["reason"].capitalize() + ".")
    if row.get("syntax_skips"):
        lines.append(
            f"Skipped {row['syntax_skips']} generated Python variants that did not compile."
        )
    unmeasured = row["cost"].get("unmeasured_history", 0)
    if unmeasured:
        lines.append(
            f"{unmeasured} distinct inputs lack a verdict here. Rerun without --quick to check them."
        )
    command = ["mosaic", "--state", row["state"]]
    if "branch" in row:
        from .call_repair import describe as description

        lines.append(description(row["branch"]))
    elif "patch" in row:
        lines.extend(
            [
                "Review the patch before applying it.",
                shlex.join(["git", "apply", "--stat", row["patch"]]),
            ]
        )
    elif "next" in row:
        lines.extend(
            [
                "Still failing on the closest measured program",
                *["  " + repr(n) for n in row["missing"]],
                shlex.join(command + ["reproduce", row["next"]]),
            ]
        )
        for test, (file, line, kind) in row.get("source_errors", {}).items():
            lines.append(f"  {test!r} raised {kind} at {file}:{line} in the saved attempt.")
        if progress := row.get("progress"):
            if "different_positions" in progress:
                different = progress["different_positions"]
                lines.append(
                    f"The failing equality went from {progress['base_differences']} to "
                    f"{len(different)} differences among {progress['positions']} values."
                )
                if focus := progress.get("focus"):
                    goal = ", ".join(map(str, focus["fix"]))
                    unit = "position" if len(focus["fix"]) == 1 else "positions"
                    lines.append(
                        f"  Start with {unit} {goal}. Preserve the other matches. "
                        f"None of {focus['observations']} comparable observations met both conditions."
                    )
                    lines.append(
                        shlex.join(
                            command + ["verify", "--against", row["next"], "--worktree", "."]
                        )
                    )
                positions = ", ".join(map(str, different[:12]))
                lines.append(
                    f"  Differing positions (starting at 1) {positions}"
                    + (" …" if len(different) > 12 else "")
                )
            else:
                lines.append(
                    "The same failing check reached additional code. Inspect these locations in the base."
                )
                for location in progress["new_regions"]:
                    lines.append(f"  {location['path']}:{location['base_edit_line']}")
    elif "recheck" in row:
        lines.append("Inspect the inconclusive checks in " + repr(row["recheck"]))
    lines.append("Audit passed. Replay it with " + shlex.join(command + ["audit", row["report"]]))
    return "\n".join(lines)
