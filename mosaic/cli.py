"""The Mosaic CLI keeps model calls explicit and Git writes opt-in."""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

from . import __version__, experience
from .adapters import import_branch, import_trace
from .audit import audit
from .control import certify, drive, history_row, read_json, reproduce, resume_point, verify_focus
from .engine import recover, verify
from .execution import capture, checkpoint, discover
from .extension import extend
from .fragments import decode, projected
from .ledger import Ledger
from .routing import read_history
from .search import METHODS, fit
from .workspace import Workspace, read_tree


def parser():
    p = argparse.ArgumentParser(
        prog="mosaic", description="Recover Git patches from executable evidence."
    )
    p.add_argument(
        "--state",
        type=Path,
        default=Path(os.getenv("MOSAIC_STATE", ".mosaic")),
        help="local task directory (default .mosaic or MOSAIC_STATE)",
    )
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="action", required=True)
    quick = sub.add_parser(
        "rescue",
        allow_abbrev=False,
        help="test patches, branches or Git worktrees against committed Python tests and audit the result",
    )
    quick.add_argument(
        "patches", nargs="*", type=Path, help="reviewed source patches against the same base"
    )
    quick.add_argument(
        "--branch", action="append", default=[], help="also capture commits your agent reverted"
    )
    quick.add_argument(
        "--worktree",
        action="append",
        type=Path,
        default=[],
        metavar="DIR",
        help="include first-parent commits, staged and tracked working changes in a Git worktree (repeatable)",
    )
    quick.add_argument("--repo", type=Path, default=Path.cwd())
    quick.add_argument("--base", default="HEAD")
    quick.add_argument("--runner", choices=("unittest", "pytest"), default="unittest")
    quick.add_argument("--start", default="tests", help="committed test directory")
    quick.add_argument("--pattern")
    quick.add_argument("--timeout", type=float, default=60)
    quick.add_argument(
        "--budget", type=int, help="new proposals per search (default 24 or plan value)"
    )
    scope = quick.add_mutually_exclusive_group()
    scope.add_argument(
        "--only",
        action="append",
        default=[],
        metavar="PATH",
        help="use only these literal source files from each attempt, keeping committed tests (repeatable)",
    )
    scope.add_argument(
        "--path",
        type=str,
        dest="paths",
        action="append",
        default=[],
        help="allow another editable file, or start with no attempts",
    )
    quick.add_argument(
        "--preserve",
        action="store_true",
        help="repair a Python change that fixed some checks and broke others (default 8 trials)",
    )
    workers = quick.add_mutually_exclusive_group()
    workers.add_argument(
        "--plan", type=Path, help="on a verified miss, use an explicit Mosaic drive plan"
    )
    workers.add_argument(
        "--by-call",
        action="store_true",
        help="after a miss, trace a pure Python function and try up to six conditional repairs",
    )
    workers.add_argument(
        "--then",
        nargs=argparse.REMAINDER,
        metavar="COMMAND",
        help="after a verified miss run this command once in a new checkout, then retry recovery",
    )
    quick.add_argument(
        "--compose",
        action="store_true",
        help="combine Python expressions or try boundary changes for one failed version",
    )
    quick.add_argument(
        "--propagate",
        action="store_true",
        help="try transferring a Python change to a related unedited site",
    )
    policies = quick.add_mutually_exclusive_group()
    policies.add_argument(
        "--coverage",
        action="store_true",
        help="trace which checks visit which edits before choosing experiments",
    )
    policies.add_argument(
        "--quick",
        action="store_true",
        help="count submitted programs against the budget instead of testing every one up front",
    )
    quick.add_argument("--json", action="store_true", help="emit a machine-readable receipt")
    scan = sub.add_parser(
        "discover", help="run reviewed tests on a pinned copy and print a JSON task"
    )
    for command in (scan, quick):
        command.add_argument(
            "--source-errors",
            action="store_true",
            help="treat supported exceptions raised inside editable functions during tests as failures",
        )
    scan.add_argument("--repo", type=Path, default=Path.cwd())
    scan.add_argument("--base", default="HEAD")
    scan.add_argument("--path", action="append", required=True, dest="paths")
    scan.add_argument(
        "--support",
        action="append",
        metavar="PATH",
        help="copy just these additional tracked files or directories (repeatable)",
    )
    scan.add_argument("--goal", required=True)
    scan.add_argument("--start", default="tests")
    scan.add_argument("--runner", choices=("unittest", "pytest"), default="unittest")
    scan.add_argument("--pattern", help="file pattern (default: runner convention)")
    scan.add_argument("--timeout", type=float, default=30)
    init = sub.add_parser("init", help="pin a Git commit and a reviewed JSON task")
    init.add_argument("task", type=Path)
    init.add_argument("--repo", type=Path, default=Path.cwd())
    init.add_argument("--base", default="HEAD")
    snap = sub.add_parser("snapshot", help="record a worktree, commit or Git patch")
    snap.add_argument("run")
    snap.add_argument("--label", default="snapshot")
    snap.add_argument(
        "--fragment",
        action="store_true",
        help="treat only the files changed by --patch as observed",
    )
    group = snap.add_mutually_exclusive_group()
    group.add_argument("--patch", type=Path)
    group.add_argument("--worktree", type=Path)
    group.add_argument("--ref")
    archive = sub.add_parser(
        "ingest", help="import an agent archive, prediction or local Git branch"
    )
    archive.add_argument("run")
    source = archive.add_mutually_exclusive_group(required=True)
    source.add_argument("file", type=Path, nargs="?")
    source.add_argument(
        "--branch", metavar="REF", help="capture each first-parent commit after the pinned base"
    )
    archive.add_argument("--instance", help="instance_id when reading predictions JSONL")
    archive.add_argument(
        "--excerpts",
        action="store_true",
        help="propose changes from uniquely anchored sed line displays in a mini-SWE-agent trace",
    )
    archive.add_argument("--usd", type=float, help="known cost of the original run")
    archive.add_argument(
        "--fragments",
        action="store_true",
        help="retain file-specific Git diffs from a mini-SWE-agent trace for budgeted proposals",
    )
    cp = sub.add_parser("checkpoint", help="save an edit from inside a running agent")
    cp.add_argument("label")
    from .feedback import parse_predictions

    ask = sub.add_parser(
        "probe", help="ask the worker supervisor to test the current edit and possible improvements"
    )
    ask.add_argument("label")
    ask.add_argument(
        "--expect",
        type=parse_predictions,
        metavar="JSON",
        help="optional check names mapped to predicted booleans",
    )
    sub.add_parser("worker-mcp", help="serve task and checkpoint tools on stdio inside a worker")
    run = sub.add_parser("run", help="launch an explicit command in a fresh monitored repository")
    run.add_argument(
        "--meter", choices=["codex"], help="record turn.completed usage from Codex JSONL"
    )
    run.add_argument("--agent", help="stable local agent identifier for outcome history")
    run.add_argument("--timeout", type=float, default=900)
    run.add_argument("--interval", type=float, default=0.25)
    run.add_argument("--from-next", type=Path)
    run.add_argument(
        "--coverage",
        action="store_true",
        help="allow up to four profiles per live feedback request",
    )
    run.add_argument(
        "--feedback",
        type=int,
        default=0,
        metavar="N",
        help="allow N distinct live probes inside the worker (0–16)",
    )
    run.add_argument(
        "--example-bytes",
        type=int,
        default=0,
        help="share up to this many bytes of rechecked example patches with the resumed worker",
    )
    run.add_argument("--inherit", action="append", default=[], metavar="ENV_NAME")
    run.add_argument("--usd", type=float, help="known cost for this run, otherwise unknown")
    run.add_argument("run")
    run.add_argument("argv", nargs=argparse.REMAINDER)
    l = sub.add_parser("inspect", help="list snapshots, run outcomes or a stored observation")
    l.add_argument("--evidence", type=int)
    l.add_argument("--tree", help="emit a Git patch for a stored tree ID")
    l.add_argument(
        "--certification", metavar="NAME", help="read progress or a completed gate receipt"
    )
    imp = sub.add_parser("import", help="pool a peer's snapshots without executing them")
    imp.add_argument("bundle", type=Path)
    imp.add_argument("--prefix", required=True)
    imp.add_argument(
        "--retest",
        action="store_true",
        help="allow a changed contract on the identical Git base and source scope",
    )
    extension = sub.add_parser("extend", help="add checks in a new task using prior rejections")
    extension.add_argument("report", type=Path)
    extension.add_argument("--checks", required=True, type=Path)
    extension.add_argument("--to", required=True, type=Path)
    sub.add_parser("export", help="write a portable, source-only bundle to stdout")
    r = sub.add_parser("recover", help="search and retest without calling any agent")
    r.add_argument("--budget", type=int, default=32, help="extra distinct candidate trees")
    r.add_argument("--seconds", type=float, help="soft wall cap checked between proposals")
    r.add_argument(
        "--method",
        choices=(*METHODS, "separate", "quick", "intervene", "preserve"),
        default="adaptive",
        help="intervene separates mixed edits, separate learns file assignments, quick budgets the history",
    )
    r.add_argument(
        "--coverage",
        action="store_true",
        help="try transfers using extra per-test line profiles from a compatible batch probe",
    )
    r.add_argument(
        "--propagate",
        action="store_true",
        help="try smaller Python edits, matching arguments, forwarding defaults and guards",
    )
    r.add_argument(
        "--compose",
        action="store_true",
        help="combine Python implementations or use boundary experiments on one failed version",
    )
    r.add_argument("--seed", type=int, default=0)
    r.add_argument("--repeat", type=int, default=2)
    r.add_argument(
        "--reuse", action="store_true", help="reuse valid local observations for unchanged inputs"
    )
    r.add_argument("--no-reduce", action="store_true", help="stop after the first passing proposal")
    r.add_argument("--policy", type=Path)
    distill = sub.add_parser("distill", help="emit one code-free JSONL record from a failed search")
    distill.add_argument("report", type=Path)
    replay = sub.add_parser(
        "reproduce", help="recheck a failed witness and show the closest recorded alternative"
    )
    replay.add_argument("card", type=Path, metavar="next.json")
    replay.add_argument("--check", help="focus on a named missing behavior")
    replay.add_argument(
        "--example-bytes",
        type=int,
        default=0,
        help="recheck and print private example patches under a total byte limit",
    )
    replay.add_argument(
        "--pair",
        action="store_true",
        help="recheck and show a minimal recorded change and its losses",
    )
    v = sub.add_parser(
        "verify", help="execute a contract against a patch, a worktree or a recorded program"
    )
    v.add_argument("--repeat", type=int, default=1)
    v.add_argument(
        "--against",
        type=Path,
        metavar="next.json",
        help="reproduce the handoff and check progress on its focused equality",
    )
    opt = v.add_mutually_exclusive_group(required=True)
    opt.add_argument("--patch", type=Path)
    opt.add_argument("--worktree", type=Path)
    opt.add_argument("--tree", help="rerun editable bytes stored under this full tree ID")
    c = sub.add_parser(
        "certify", help="replay the base, pool and solution against a second contract"
    )
    c.add_argument("report", type=Path)
    c.add_argument("--gate", required=True, type=Path)
    c.add_argument("--repeat", type=int, default=2)
    checkpoints = c.add_mutually_exclusive_group()
    checkpoints.add_argument(
        "--checkpoint", metavar="NAME", help="save progress under a new name in this task ledger"
    )
    checkpoints.add_argument(
        "--resume",
        metavar="NAME",
        help="continue an interrupted certification and recheck the base and solution",
    )
    c.add_argument(
        "--refine-to",
        type=Path,
        help="after stable rejection, create a new task with checks that block observed false positives",
    )
    audit_command = sub.add_parser(
        "audit", help="verify patch, evidence and search decisions without running tests"
    )
    audit_command.add_argument("report", type=Path)
    combine = sub.add_parser(
        "combine",
        help="combine failed versions of a pure Python function using results or observed calls",
    )
    combine.add_argument("call", nargs="?", metavar="path.py:function")
    combine.add_argument(
        "--by-call",
        action="store_true",
        help="infer which version to call from the test traces, without labeled examples",
    )
    combine.add_argument(
        "--trials",
        type=int,
        help="try up to this many branches with --by-call (0 to 16, default 6)",
    )
    combine.add_argument(
        "examples",
        nargs="?",
        type=Path,
        help="JSON calls with args and expected, defaults to literal test equalities",
    )
    combine.add_argument(
        "--worktree",
        type=Path,
        help="check an additional implementation and try the combination now",
    )
    combine.add_argument(
        "--simplify",
        choices=("integers", "nonnegative"),
        help="try a shorter formula with an equivalence check on the specified integer domain",
    )
    combine.add_argument("--request", help="require this previously measured scope")
    combine.add_argument(
        "--json", action="store_true", help="print machine-readable evidence even on a terminal"
    )
    ch = sub.add_parser(
        "challenge",
        help="find a small Python call that distinguishes passing repairs or Git commits",
    )
    source = ch.add_mutually_exclusive_group()
    source.add_argument(
        "report", nargs="?", type=Path, help="defaults to the latest local recovery"
    )
    source.add_argument(
        "--git", nargs=2, metavar=("OLD", "NEW"), help="compare trusted revisions without a ledger"
    )
    ch.add_argument(
        "--call", metavar="FILE:NAME", help="top-level function, inferred when unambiguous"
    )
    ch.add_argument(
        "--pytest",
        action="append",
        default=[],
        metavar="PATH_OR_NODE",
        help="learn inputs by running selected trusted tests on the first version (repeatable)",
    )
    ch.add_argument(
        "--explore",
        type=int,
        default=0,
        metavar="N",
        help="test up to N other edit combinations near a passing repair before comparing behavior",
    )
    ch.add_argument("--budget", type=int, default=128, help="distinct calls per version (1–512)")
    ch.add_argument(
        "--seed",
        action="append",
        default=[],
        metavar="JSON",
        help="try these positional arguments and variants",
    )
    ch.add_argument("--input", metavar="JSON", help="replay just these positional arguments")
    ch.add_argument("--accept", metavar="ID", help="choose an observed behavior on explicit replay")
    output = ch.add_mutually_exclusive_group()
    output.add_argument(
        "--text", action="store_true", help="show the call, answers and ready review commands"
    )
    output.add_argument("--json", action="store_true", help="emit machine-readable observations")
    output.add_argument(
        "--review",
        action="store_true",
        help="in a terminal, choose a behavior and verify a new test or child task",
    )
    destination = ch.add_mutually_exclusive_group()
    destination.add_argument("--test", type=Path, help="write one new Python regression test")
    destination.add_argument(
        "--to", type=Path, help="make a new task requiring the reviewed behavior"
    )
    learn = sub.add_parser("learn", help="fit an auditable search order from local gate receipts")
    learn.add_argument("receipts", nargs="+", type=Path)
    d = sub.add_parser("drive", help="run an explicit bounded agent plan, recovering between calls")
    d.add_argument("plan", type=Path)
    d.add_argument("--policy", type=Path)
    for command in (r, d):
        sources = command.add_mutually_exclusive_group()
        sources.add_argument(
            "--memory",
            type=Path,
            metavar="DIR",
            help="use earlier preferences and record new evidence from unresolved tasks",
        )
        sources.add_argument(
            "--experience",
            type=Path,
            help="rank local edits using distill JSONL from earlier failures",
        )
    d.add_argument(
        "--history", type=Path, help="choose among the declared agents using previous attempts"
    )
    rate = sub.add_parser(
        "history", help="grade priced attempts against a second contract and emit one JSONL row"
    )
    rate.add_argument("--gate", required=True, type=Path)
    rate.add_argument("--family", required=True)
    rate.add_argument(
        "--repeats",
        action="store_true",
        help="include all priced fresh-base attempts and their durations",
    )
    route = sub.add_parser(
        "route", help="estimate a sequence from local history without invoking any agents"
    )
    route.add_argument("request", type=Path)
    route.add_argument("--history", required=True, type=Path)
    return p


def emit(obj):
    print(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False))


def dispatch(args, ledger):
    ws = ledger.ws
    action = args.action
    if action == "recover" and (args.experience or args.memory) and args.method != "adaptive":
        raise ValueError("experience applies only to adaptive recovery")
    if action in ("recover", "drive"):
        memory = experience.Memory(args.memory, ws) if args.memory else None
        records = (
            experience.read(args.experience)
            if args.experience
            else (memory.history or None if memory else None)
        )
    if action == "init":
        emit({"base": ws.revision, "task": ws.key, "state": str(ledger.state), "checks": ws.names})
    elif action == "snapshot":
        fragment = None
        if args.fragment:
            if not args.patch:
                raise ValueError("--fragment requires --patch")
            tree, fragment = decode(ws, args.patch.read_bytes())
        elif args.patch:
            tree = ws.apply(args.patch.read_bytes())
        elif args.ref:
            tree = Workspace(ws.repo, ws.state, args.ref, {**ws.spec, "support": []}).base
        else:
            tree = read_tree(args.worktree or ws.repo, ws.base)
        emit({"tree": ledger.record(args.run, args.label, tree, fragment=fragment)})
    elif action == "ingest":
        if args.branch is not None:
            if args.fragments or args.excerpts:
                raise ValueError("--fragments and --excerpts require a mini-SWE-agent trajectory")
            if args.instance is not None:
                raise ValueError("--instance applies only to prediction files")
            emit(import_branch(ledger, args.run, args.branch, usd=args.usd))
        else:
            emit(
                import_trace(
                    ledger,
                    args.run,
                    args.file,
                    instance=args.instance,
                    usd=args.usd,
                    fragments=args.fragments,
                    excerpts=args.excerpts,
                )
            )
    elif action == "run":
        if args.example_bytes and not args.from_next:
            raise ValueError("--example-bytes needs --from-next")
        tree, task = None, None
        if args.from_next:
            tree, task = resume_point(ledger, args.from_next, example_bytes=args.example_bytes)
        argv = args.argv[1:] if args.argv[:1] == ["--"] else args.argv
        outcome = capture(
            ledger,
            args.run,
            argv,
            timeout=args.timeout,
            interval=args.interval,
            tree=tree,
            task=task,
            usd=args.usd,
            meter=args.meter,
            agent=args.agent,
            inherit=args.inherit,
            feedback=args.feedback,
            coverage=args.coverage,
        )
        emit(outcome)
        return 0 if outcome["exit"] == 0 else 1
    elif action == "inspect":
        if args.certification is not None:
            from .certification import inspect_certification

            if args.tree is not None or args.evidence is not None:
                raise ValueError("inspect one certification, tree or observation at a time")
            emit(inspect_certification(ledger, args.certification))
        elif args.tree:
            part = next(
                (s for s in ledger.snapshots() if s["tree"] == args.tree and "fragment" in s),
                None,
            )
            tree = ws.base | projected(ledger, part) if part else ledger.tree(args.tree)
            sys.stdout.buffer.write(ws.patch(tree))
        elif args.evidence:
            row = ledger.db.execute(
                "SELECT tree,record FROM evidence WHERE seq=?", (args.evidence,)
            ).fetchone()
            if not row:
                raise ValueError("no such observation")
            emit({"tree": row[0], **json.loads(row[1])})
        else:
            emit(
                {
                    "base": ws.revision,
                    "task": ws.spec,
                    "snapshots": ledger.snapshots(),
                    "runs": ledger.runs(),
                }
            )
    elif action == "extend":
        emit(extend(ledger, args.report, read_json(args.checks), args.to))
    elif action == "export":
        emit(ledger.export())
    elif action == "import":
        emit({"records": ledger.ingest(read_json(args.bundle), args.prefix, retest=args.retest)})
    elif action == "distill":
        print(json.dumps(experience.distill(ledger, args.report), sort_keys=True, allow_nan=False))
    elif action == "reproduce":
        emit(
            reproduce(
                ledger, args.card, args.check, pair=args.pair, example_bytes=args.example_bytes
            )
        )
    elif action == "recover":
        result, folder = recover(
            ledger,
            method=args.method,
            experience=records,
            coverage=args.coverage,
            propagate=args.propagate,
            compose=args.compose,
            reduce=not args.no_reduce,
            budget=args.budget,
            seed=args.seed,
            seconds=args.seconds,
            reuse=args.reuse,
            repeat=args.repeat,
            policy=read_json(args.policy) if args.policy else None,
        )
        emit(
            {
                "status": result["status"],
                "directory": str(folder),
                **(
                    {"recheck": str(folder / "recheck.json")}
                    if (folder / "recheck.json").is_file()
                    else {}
                ),
                **({"memory": memory.finish(ledger, folder)} if memory else {}),
                "new_over_failed_pool": result.get("new_over_failed_pool"),
                **({"excerpt_match": True} if result.get("excerpt_match") else {}),
                "attempts": result["attempts"],
                "first_hit": result.get("first_hit"),
                "single_deletion_minimal": result.get("single_deletion_minimal"),
                "cost": result["cost"],
                "wall_seconds": result["wall_seconds"],
                "residual": result["residual"],
                **(
                    {"scope_certificate": result["scope_certificate"]}
                    if "scope_certificate" in result
                    else {}
                ),
            }
        )
        if result["status"] in ("broken_base", "unstable", "inconclusive"):
            return 2
        return 0 if result["winner"] is not None or result["status"] == "already_passes" else 1
    elif action == "combine":
        if args.by_call:
            from .call_repair import describe, repair

            if args.examples or args.simplify:
                raise ValueError("--by-call uses the existing tests. Omit examples and --simplify")
            result = repair(
                ledger, args.call, args.trials, request=args.request, worktree=args.worktree
            )
        else:
            from .combine import combine, describe

            if not args.call or args.trials is not None:
                raise ValueError("specify path.py:function or use --by-call for trace-based trials")
            result = combine(
                ledger,
                args.call,
                args.examples,
                worktree=args.worktree,
                request=args.request,
                simplify=args.simplify,
            )
        if sys.stdout.isatty() and not args.json:
            print(describe(result))
        else:
            emit(result)
        return 0 if "patch" in result else 1
    elif action == "verify":
        patch = args.patch.read_bytes() if args.patch else None
        if args.tree is not None:
            tree = ledger.tree(args.tree)
        else:
            tree = ws.apply(patch) if patch is not None else read_tree(args.worktree, ws.base)
        if args.against:
            result = verify_focus(ledger, args.against, tree, args.repeat, patch=patch)
        else:
            result = verify(ledger, tree, args.repeat)
        emit(result)
        if any(r["error"] for r in result["runs"]):
            return 2
        return 0 if result["passed"] else 1
    elif action == "audit":
        location = args.report.resolve().parent.parent
        if location in {ledger.state / "combinations", ledger.state / "branches"}:
            if location == ledger.state / "branches":
                from .call_repair import audit as check
            else:
                from .combination_audit import audit as check

            try:
                emit(check(ledger, args.report.resolve()))
            except (IndexError, AttributeError) as exc:
                raise ValueError("invalid combination data") from exc
        else:
            emit(audit(ledger, args.report))
    elif action == "certify":
        result = certify(
            ledger,
            args.report,
            read_json(args.gate),
            args.repeat,
            refine_to=args.refine_to,
            checkpoint=args.checkpoint,
            resume=args.resume,
        )
        emit(result)
        if result["status"] == "inconclusive":
            return 2
        return 0 if result["passed"] else 1
    elif action == "history":
        print(
            json.dumps(
                history_row(ledger, read_json(args.gate), args.family, repeats=args.repeats),
                allow_nan=False,
            )
        )
    elif action == "drive":
        result = drive(
            ledger,
            read_json(args.plan),
            policy=read_json(args.policy) if args.policy else None,
            router=read_history(args.history) if args.history else None,
            experience=records,
        )
        if memory:
            result["memory"] = memory.finish(ledger, Path(result["history"][-1]["result"]))
        emit(result)
        return 0 if result["solved"] else 1
    return 0


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.action == "challenge":
            from .challenge import challenge, describe

            if args.review:
                if args.to or args.test or args.accept:
                    raise ValueError("use --review alone or --accept with --test or --to")
                if not sys.stdin.isatty() or not sys.stdout.isatty():
                    raise ValueError(
                        "--review needs an interactive terminal. Use --json for scripts"
                    )
            if args.git:
                result = challenge(args)
            else:
                with Ledger(args.state) as ledger:
                    result = challenge(args, ledger)
            if args.review or args.text or (not args.json and sys.stdout.isatty()):
                replay = describe(result, args.review)
                if replay:
                    return main([*replay[1:], "--text"])
            else:
                emit(result)
            return 2 if result["status"] == "inconclusive" else 0
        if args.action == "worker-mcp":
            from .worker_mcp import serve

            serve()
            return 0
        if args.action == "probe":
            from .feedback import probe

            receipt = probe(args.label, args.expect)
            emit(receipt)
            return 0 if receipt.get("report") else 2
        if args.action == "checkpoint":
            emit(checkpoint(args.label))
            return 0
        if args.action == "rescue":
            from .rescue import describe, rescue

            plan = None
            if args.plan is not None:
                plan = read_json(args.plan)
                if not isinstance(plan, dict):
                    raise TypeError("expected a worker plan object")
            if args.then is not None:
                if not args.then or not args.then[0]:
                    raise ValueError("--then requires a worker command")
                plan = {
                    "reserve_usd": 0,
                    "agents": [
                        {
                            "name": Path(args.then[0]).name,
                            "argv": args.then,
                            "limit": 1,
                            "reserve_usd": 0,
                            "timeout": 900,
                        }
                    ],
                }
            result = rescue(
                args.state,
                args.repo,
                args.base,
                args.patches,
                args.branch,
                runner=args.runner,
                source_errors=args.source_errors,
                start=args.start,
                pattern=args.pattern,
                timeout=args.timeout,
                budget=args.budget,
                quick=args.quick,
                coverage=args.coverage,
                worktrees=args.worktree,
                paths=args.paths,
                only=args.only,
                propagate=args.propagate,
                plan=plan,
                by_call=args.by_call,
                preserve=args.preserve,
                compose=args.compose,
            )
            if args.json or not sys.stdout.isatty():
                emit(result)
            else:
                print(describe(result))
            if result["status"] in ("inconclusive", "unstable", "broken_base"):
                return 2
            return 0 if "patch" in result or result["status"] == "already_passes" else 1
        if args.action == "discover":
            emit(
                discover(
                    args.repo,
                    args.base,
                    args.paths,
                    args.goal,
                    args.start,
                    args.pattern,
                    args.timeout,
                    support=args.support,
                    runner=args.runner,
                    source_errors=args.source_errors,
                )
            )
            return 0
        if args.action == "route":
            router = read_history(args.history)
            request = read_json(args.request)
            emit((router.pair if "strategy" in request else router.advise)(**request))
            return 0
        if args.action == "learn":
            records = [read_json(p) for p in args.receipts]
            if not all(r.get("new_over_failed_pool") and r.get("passed") for r in records):
                raise ValueError(
                    "only independently checked new solutions can provide training votes"
                )
            emit(fit(records))
            return 0
        kw = (
            {"repo": args.repo, "spec": read_json(args.task), "revision": args.base}
            if args.action == "init"
            else {}
        )
        with Ledger(args.state, **kw) as ledger:
            return dispatch(args, ledger)
    except (
        KeyError,
        ValueError,
        TypeError,
        OSError,
        sqlite3.Error,
        subprocess.TimeoutExpired,
    ) as exc:
        print(f"mosaic: {exc}", file=sys.stderr)
        return 2
