"""Bounded model-facing loop, separate from model-free recovery."""

from __future__ import annotations

import json
import math
import time
from pathlib import Path

from . import demonstrations
from . import feedback as live
from .audit import validated
from .diagnosis import contrast, examples, isolate, labels
from .edits import bits
from .engine import recover, verify
from .execution import capture, evaluate
from .extension import extend, gate_names, rejection_cover, stronger
from .factors import consistent
from .portfolio import Plan, money
from .search import feedback
from .workspace import Workspace, _check_command, digest, expand


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def resume_point(ledger, card, *, example_bytes=0, charges=None):
    """Require a fresh reproduction before an external command is started."""
    tree, task, receipt = _replay(ledger, card, example_bytes=example_bytes)
    if charges is not None:
        charges.update({k: receipt[k] for k in ("test_processes", "test_wall_seconds")})
    if example_bytes:
        # The private preview can contain code. Never put it into a prompt.
        for entry in receipt["demonstrations"]["patches"]:
            del entry["patch"]
        task = {
            **task,
            "demonstrations": receipt["demonstrations"],
            "replay_cost": {k: receipt[k] for k in ("test_processes", "test_wall_seconds")},
        }
    return tree, {**task, "examples": receipt["examples"]}


def reproduce(ledger, card, check=None, *, pair=False, example_bytes=0):
    """Replay the witness without dispatching a worker or editing the checkout."""
    return _replay(ledger, card, check, pair=pair, example_bytes=example_bytes)[2]


def verify_focus(ledger, card, tree, repeat=1, *, patch=None):
    """Recheck the witness before scoring a candidate against the same failing equality."""
    from .comparisons import assess

    if repeat < 1:
        raise ValueError("positive repeat required")
    identity = ledger.ws.fingerprint()
    _, task, previous = _replay(ledger, card)
    progress = task.get("progress", {})
    if "focus" not in progress:
        raise ValueError("this handoff has no focused comparison")
    ledger.ws.require_fingerprint(identity)
    result = verify(ledger, tree, repeat, patch=patch)
    ledger.ws.require_fingerprint(identity)
    observations = [assess(progress, r, result["admissible"]) for r in result["runs"]]
    stable = all(item == observations[0] for item in observations)
    result["focus"] = {
        "witness": previous["tree"],
        "report": previous["report"],
        "met": observations[0]["met"] if stable else None,
        "runs": observations,
    }
    result["test_processes"] = previous["test_processes"] + sum(
        len(r["commands"]) for r in result["runs"]
    )
    result["test_wall_seconds"] = previous["test_wall_seconds"] + sum(
        r["elapsed"] for r in result["runs"]
    )
    return result


def _replay(ledger, card, check=None, *, pair=False, example_bytes=0):
    demonstrations.check_budget(example_bytes)
    if pair and example_bytes:
        raise ValueError("choose one of --pair and --example-bytes")
    if Path(card).name != "next.json":
        raise ValueError("expected the recorded next.json")
    path = Path(card).with_name("report.json")
    _, report, space, task = validated(ledger, path)
    if report["status"] == "inconclusive":
        raise ValueError("inconclusive search, resolve probe errors before retrying")
    if not task:
        raise ValueError("expected a recorded residual task")
    origins = [{k: v for k, v in s.items() if k != "mask"} for s in report["snapshots"]]

    def fresh():
        if (
            not ledger.current(path.parent.name, origins)
            or report["fingerprint"] != ledger.ws.fingerprint()
            or ledger.disputed(report)
        ):
            raise ValueError(
                "handoff superseded by a new search, changed inputs or contrary evidence, recover again"
            )

    fresh()
    if oid := ledger.observed_success(report["fingerprint"]):
        raise ValueError(f"previous pass found, inspect --tree {oid} and verify before retrying")
    ws = ledger.ws
    choice = task.get("contrast")
    if check is not None or choice is None:
        choice = contrast(report["trace"], ws.names, task, space.valid, check)
    demonstrated = examples(report["trace"], ws.names, task, space.valid)
    patch = Path(card).with_name("witness.patch").read_bytes()
    if task["task"] != ws.key or task["patch_sha256"] != digest(patch):
        raise ValueError("handoff identity mismatch")
    tree = ws.apply(patch)
    if digest(tree) != task["tree"]:
        raise ValueError("handoff tree mismatch")
    record = evaluate(ws, tree, fingerprint=report["fingerprint"])
    seq = ledger.measure(tree, report["fingerprint"], record)
    current = record["checks"]
    if (
        record["error"]
        or ledger.contradiction(task["tree"], report["fingerprint"], record["passed"])
        or task.get("source_errors") != record.get("source_errors")
        or sorted(task["missing"]) != sorted(k for k, v in current.items() if not v)
        or sorted(task["preserve"]) != sorted(k for k, v in current.items() if v)
    ):
        raise ValueError("handoff no longer reproduces, recover again")
    if "different_positions" in task.get("progress", {}):
        original = next(row for row in report["trace"] if row["tree"] == task["tree"])
        if not record.get("comparison") or record["comparison"] != original.get("comparison"):
            raise ValueError("handoff comparison no longer reproduces, recover again")
    records = [record]
    extra = {}
    scopes = ws.spec.get("isolate", {})
    answers = {}
    if scopes:
        consistent(answers, scopes, tree, current)

    def confirm(row, program):
        measured = seq
        if row["tree"] != task["tree"]:
            fresh()
            run = evaluate(ws, program, fingerprint=report["fingerprint"])
            measured = ledger.measure(program, report["fingerprint"], run)
            records.append(run)
            if (
                run["error"]
                or run["checks"] != row["checks"]
                or (scopes and not consistent(answers, scopes, program, run["checks"]))
            ):
                label = "pair" if pair else "example"
                raise ValueError(f"{label} no longer reproduces, recover again")
        return {"tree": row["tree"], "mask": row["mask"], "evidence": measured}

    if example_bytes:
        extra["demonstrations"] = demonstrations.prepare(
            ws, space, report["trace"], task, tree, example_bytes, confirm
        )
    if pair:
        ends = isolate(report["trace"], ws.names, task, space.valid, choice["check"])
        extra["pair"] = None
        if ends:
            left, right = ends
            start, end = (space.render(r["mask"]) for r in ends)
            delta = ws.patch(end, base=start)
            if ws.apply(delta, base=start) != end:
                raise ValueError("transition patch did not apply exactly")

            extra["pair"] = {
                "check": choice["check"],
                "before": confirm(left, start),
                "after": confirm(right, end),
                "add": list(bits(right["mask"] & ~left["mask"])),
                "remove": list(bits(left["mask"] & ~right["mask"])),
                "gains": labels(right["passed"] & ~left["passed"], ws.names),
                "losses": labels(left["passed"] & ~right["passed"], ws.names),
                "patch": delta.decode(),
            }
    fresh()
    return (
        tree,
        task,
        {
            "status": "reproduced",
            "task": ws.key,
            "report": path.parent.name,
            "scope": task["scope"],
            "tree": task["tree"],
            "missing": task["missing"],
            "preserve": task["preserve"],
            "incompatible": task["incompatible"],
            **(
                {"scope_certificate": task["scope_certificate"]}
                if "scope_certificate" in task
                else {}
            ),
            "contrast": choice,
            **({"progress": task["progress"]} if "progress" in task else {}),
            **({"source_errors": task["source_errors"]} if "source_errors" in task else {}),
            "examples": demonstrated,
            "evidence": seq,
            "checks": current,
            **extra,
            "test_processes": sum(len(r["commands"]) for r in records),
            "test_wall_seconds": sum(r["elapsed"] for r in records),
            "recovery_model_calls": 0,
        },
    )


def _gate(ws, spec):
    gate = Workspace(ws.repo, ws.state, ws.revision, spec)
    if gate.base != ws.base or gate.spec.get("requires", {}) != ws.spec.get("requires", {}):
        raise ValueError("gate must use the same editable paths and requirements")
    public = {tuple(expand(c)) for c in ws.commands()}
    if any(tuple(expand(c)) in public for c in gate.commands()):
        raise ValueError("provide a separate gate command")
    return gate


def history_row(ledger, spec, family, *, repeats=False):
    """Grade the first priced attempt or all independent base attempts."""
    ws = ledger.ws
    gate = _gate(ws, spec)
    fingerprint = gate.fingerprint()
    negative = evaluate(gate, gate.base, fingerprint=fingerprint)
    if negative["error"] or negative["passed"] == gate.target:
        raise ValueError("gate must reject the base without errors")
    scopes = spec.get("isolate", {})
    answers = {}
    consistent(answers, scopes, gate.base, negative["checks"])
    terminals = {}
    for s in ledger.snapshots():
        if s["label"] == "terminal" and terminals.setdefault(s["run"], s["tree"]) != s["tree"]:
            raise ValueError("ambiguous terminal snapshot")
    results = {}
    for row in ledger.runs():
        agent = row["agent"]
        if (agent in results and not repeats) or row["usd"] is None or row["run"] not in terminals:
            continue
        outcome = row["outcome"]
        if not outcome or outcome.get("status") == "interrupted":
            raise ValueError("unresolved worker, cannot grade terminal")
        if repeats and (
            not outcome.get("independent")
            or outcome.get("status") == "error"
            or outcome.get("start_tree") != digest(ws.base)
        ):
            continue
        oid = terminals[row["run"]]
        if outcome.get("terminal", oid) != oid:
            raise ValueError("terminal does not match worker outcome")
        tree = ledger.tree(oid)
        result = evaluate(gate, tree, fingerprint=fingerprint)
        if result["error"]:
            raise ValueError("gate error on terminal snapshot, refusing to mislabel outcome")
        if not consistent(answers, scopes, tree, result["checks"]):
            raise ValueError("contradictory scoped gate answers")
        attempt = {
            "passed": gate.admissible(tree) and result["passed"] == gate.target,
            "usd": row["usd"],
        }
        entry = results.setdefault(agent, attempt.copy())
        if repeats:
            entry.setdefault("trials", []).append({**attempt, "seconds": money(outcome["elapsed"])})
    if not results:
        raise ValueError("need priced terminal attempts to write a history row")
    gate.require_fingerprint(fingerprint)
    return {"task": ws.key, "family": family, "gate": fingerprint, "outcomes": results}


def certify(ledger, report_path, spec, repeat=2, *, refine_to=None, checkpoint=None, resume=None):
    """Replay a sealed proposal, base and full input pool on a second contract."""
    from .certification import checkpoint_run

    with checkpoint_run(ledger, checkpoint, resume) as progress:
        return _certify(ledger, report_path, spec, repeat, refine_to, progress)


def _certify(ledger, report_path, spec, repeat, refine_to, progress):
    from .solutions import checked

    summary, report, _, _ = checked(ledger, report_path)
    ws = ledger.ws
    assembled = "assembly" in report
    if report["task"] != ws.key or (not assembled and report["winner"] is None) or repeat < 1:
        raise ValueError("expected a solution report for this task and a positive repeat count")
    gate = _gate(ws, spec)
    if refine_to is not None:
        if repeat < 2:
            raise ValueError("refinement needs at least two repeated confirmations")
        if "probe" in spec:
            raise ValueError("refinement requires individual gate commands")
        if gate.files != ws.files or spec.get("epoch") != ws.spec.get("epoch"):
            raise ValueError("refinement requires the same checkout and epoch")
        if Path(refine_to).exists() or Path(refine_to).is_symlink():
            raise ValueError("refinement needs a new state directory")
        mapping = gate_names(ws.names, spec["checks"])
        stronger(ws.spec, {mapping[n]: cmd for n, cmd in spec["checks"].items()})
    fingerprint = gate.fingerprint()
    patch = Path(report_path).with_name("solution.patch").read_bytes()
    tree = gate.apply(patch)
    if (
        not gate.admissible(tree)
        or digest(patch) != report["patch_sha256"]
        or digest(tree) != report["tree"]
    ):
        raise ValueError("solution bytes differ from the report")
    # Even an identical file imported by another run changes the source
    # attribution. Check the complete sequence before and after grading.
    pool = [{k: v for k, v in s.items() if k != "mask"} for s in report["snapshots"]]
    originals = sorted({s["tree"] for s in pool if "fragment" not in s})
    if pool != ledger.snapshots():
        raise ValueError("pool changed since recovery")

    if progress:
        ws.require_fingerprint(report["fingerprint"])
        progress.open(gate, fingerprint, report, repeat, refine_to, set(originals))

    def test(t, role):
        oid = digest(t)
        if progress:
            if role == "input" and oid in progress.reused:
                return progress.reused[oid]
            progress.begin(role, oid)
        result = evaluate(gate, t, fingerprint=fingerprint)
        record = {
            "tree": oid,
            "passed": None if result["error"] else result["passed"] == gate.target,
            "checks": result["checks"],
            "error": result["error"],
            "seconds": result["elapsed"],
        }
        if progress:
            progress.record(role, record, len(result["commands"]))
        return record

    negative = test(gate.base, "base")
    controls = [test(ledger.tree(oid), "input") for oid in originals]
    outcomes = [test(tree, "confirmation") for _ in range(repeat)]
    previous = progress.previous if progress else []
    # A nomination can duplicate an input. Compare entire check vectors,
    # since two inconsistent rejections do not establish a stable failure.
    observed = {}
    answers = {}
    scopes = spec.get("isolate", {})
    complete = (
        all(
            r["passed"] is not None
            and observed.setdefault(r["tree"], r["checks"]) == r["checks"]
            and (not scopes or consistent(answers, scopes, ledger.tree(r["tree"]), r["checks"]))
            for r in (*previous, negative, *controls, *outcomes)
        )
        and gate.fingerprint() == fingerprint
        and ws.fingerprint() == report["fingerprint"]
        and not any(
            ledger.contradiction(r["tree"], report["fingerprint"], r["passed"], r.get("unknown", 0))
            for r in report["trace"]
            if r["role"] in ("base", "input") or r["tree"] == report["tree"]
        )
        and pool == ledger.snapshots()
    )
    passed = complete and negative["passed"] is False and all(r["passed"] for r in outcomes)
    new = bool(
        passed
        and report["new_over_failed_pool"]
        and originals
        and digest(tree) not in originals
        and all(r["passed"] is False for r in controls)
    )
    # A generated function has no winning arm in the parent's edit search.
    votes = {} if assembled else feedback(report, passed)
    receipt = {
        "version": 1,
        "task": ws.key,
        "report": report["receipt"] if assembled else digest(report),
        **(
            {"assembly": report["assembly"], "source_report": report["source_report"]}
            if assembled
            else {}
        ),
        "gate": fingerprint,
        "status": "inconclusive" if not complete else "passed" if passed else "rejected",
        "base": negative,
        "inputs": controls,
        "confirmations": outcomes,
        "passed": passed,
        "new_over_failed_pool": new,
        **({"excerpt_match": True} if report.get("excerpt_match") else {}),
        "contributors": summary["contributors"],
        **({"after_handoff": summary["after_handoff"]} if "after_handoff" in summary else {}),
        "votes": votes if new else {},
    }
    if refine_to is not None and complete and not passed and negative["passed"] is False:
        public = {
            r["tree"] for r in report["trace"] if r["passed"] == ws.target and not r.get("unknown")
        }
        rejected = {
            oid: checks
            for oid, checks in observed.items()
            if oid in public and not all(checks.values())
        }
        cover = rejection_cover(rejected)
        names = {mapping[n]: n for n in cover["checks"]}
        extra = {key: spec["checks"][n] for key, n in names.items()}
        # Project only promoted commands. A receipt is never itself
        # executable input, and no passing tree can cross this boundary.
        columns = {
            oid: {key: checks[n] for key, n in names.items()} for oid, checks in observed.items()
        }
        child = extend(ledger, report_path, extra, refine_to, gate=(gate, fingerprint, columns))
        receipt["refinement"] = {**cover, **child, "checks": list(names), "gate_names": names}
    if progress:
        progress.finish(receipt)
    return receipt


def _select(plan, used, missing, remaining):
    options = []
    for i, agent in enumerate(plan):
        count = used.get(agent["name"], 0)
        if count >= agent["limit"] or agent["reserve_usd"] > remaining + 1e-9:
            continue
        overlap = len(set(agent.get("checks", [])) & set(missing))
        # Prefer an untried specialist. Declining utility lets an independent
        # worker take over when the contract is still unmet.
        utility = (1 + overlap) / (1 + count)
        options.append((-utility, agent["reserve_usd"], i, agent))
    return min(options)[3] if options else None


def _invocation(history, runs, start):
    """Charge actual work in this call, excluding reservations and older searches."""
    launched = {step["run"] for step in history if "run" in step}
    agents = [r for r in runs if r["run"] in launched]
    if len(agents) != len(launched):
        raise ValueError("worker receipt missing")
    feedback = [r["outcome"]["feedback"] for r in agents if "feedback" in r["outcome"]]
    parts = {
        "search": [s["search"] for s in history],
        "handoff": [s["handoff"] for s in history if "handoff" in s],
        "feedback": feedback,
    }
    fields = ("test_processes", "test_wall_seconds")
    charges = {
        stage: {k: sum(v[k] for v in costs) for k in fields} for stage, costs in parts.items()
    }
    return {
        "seconds": time.monotonic() - start,
        "attempts": sum(s["search"]["attempts"] for s in history)
        + sum(f["attempts"] for f in feedback),
        "feedback_attempts": sum(f["attempts"] for f in feedback),
        "stages": charges,
        **{k: sum(c[k] for c in charges.values()) for k in fields},
        "test_cost_complete": all(c.get("cost_complete", False) for c in feedback),
        "launches": len(agents),
        "agent_seconds": sum(r["outcome"]["elapsed"] for r in agents),
        "agent_usd": None
        if any(r["usd"] is None for r in agents)
        else sum(r["usd"] for r in agents),
        "recovery_model_calls": 0,
    }


def validate_plan(plan, names, *, router=None, task=None):
    """Reject an unusable team before writing any worker input to the ledger."""
    if not isinstance(plan, dict):
        raise TypeError("expected a worker plan object")
    agents = plan["agents"]
    if not isinstance(agents, list) or not all(isinstance(a, dict) for a in agents):
        raise ValueError("expected a list of worker configurations")
    if any(type(plan.get(k, False)) is not bool for k in ("coverage", "propagate", "compose")):
        raise ValueError("expected boolean search options")
    if type(plan.get("search_budget", 24)) is not int or plan.get("search_budget", 24) < 0:
        raise ValueError("expected a nonnegative search budget")
    horizon = None
    options = plan.get("routing", {})
    if not isinstance(options, dict):
        raise TypeError("expected a routing configuration")
    paired = "strategy" in options
    keys = (
        {"strategy", "loss_usd", "second_usd"}
        if paired
        else {"first", "loss_usd", "attempts", "family", "adapt_spend"}
    )
    if set(options) - keys:
        raise ValueError("unsupported options for the selected routing policy")
    if options and router is None:
        raise ValueError("a routing plan needs --history")
    if router and task in router.tasks:
        raise ValueError("routing history contains this task")
    if router and options.get("first") and options["first"] not in {a["name"] for a in agents}:
        raise ValueError("starting agent must be in the approved plan")
    if router and not paired:
        horizon = options.get("attempts", 3)
        if type(horizon) is not int or not 1 <= horizon <= 3:
            raise ValueError("history-based plans support one to three attempts")
        money(options.get("loss_usd", 2.0))
    budget = plan["reserve_usd"]
    if (
        not agents
        or not math.isfinite(budget)
        or budget < 0
        or len({a["name"] for a in agents}) != len(agents)
    ):
        raise ValueError("expected distinct agent names and a nonnegative reservation limit")
    for a in agents:
        _check_command(a["argv"])
        demonstrations.check_budget(a.get("example_bytes", 0))
        if live.limit(a.get("feedback", 0)) and paired:
            raise ValueError("independent repeat agents cannot use live feedback")
        if paired and a.get("example_bytes"):
            raise ValueError("independent repeat agents cannot receive example patches")
        if a.get("usd") is not None and money(a["usd"]) > a["reserve_usd"]:
            raise ValueError("fixed price exceeds agent reservation")
        if (
            not isinstance(a["name"], str)
            or not a["name"].strip()
            or a.get("meter") not in (None, "codex")
            or not isinstance(a.get("inherit", []), list)
            or not all(
                isinstance(env, str) and env and "=" not in env and "\0" not in env
                for env in a.get("inherit", [])
            )
            or type(a.get("interval", 0.25)) not in (int, float)
            or not math.isfinite(a.get("interval", 0.25))
            or a.get("interval", 0.25) <= 0
            or type(a["limit"]) is not int
            or a["limit"] < 1
            or not 0 <= a["reserve_usd"] <= budget
            or not 0 < a["timeout"] <= 86400
            or set(a.get("checks", [])) - set(names)
        ):
            raise ValueError("invalid agent limits or skills")
    if plan.get("on_timeout", "stop") not in ("stop", "continue"):
        raise ValueError("on_timeout must be stop or continue")
    return agents, budget, options, paired, horizon


def drive(
    ledger,
    plan,
    *,
    policy=None,
    router=None,
    experience=None,
    method="adaptive",
    search_budget=None,
    coverage=False,
):
    """Alternate recovery and explicit, prepaid-in-the-plan agent calls.

    Run IDs double as idempotency keys. Interrupted jobs require inspection.
    Reservation accounting controls scheduling, not vendor billing.
    """
    begin = time.monotonic()
    agents, budget, options, paired, horizon = validate_plan(
        plan, ledger.ws.names, router=router, task=ledger.ws.key
    )
    if search_budget is None:
        search_budget = plan.get("search_budget", 24)
    coverage = coverage or plan.get("coverage", False)
    prefix = "drive-" + digest(plan)[:16] + "/"
    used = {a["name"]: 0 for a in agents}
    costs = {a["name"]: a["reserve_usd"] for a in agents}
    limits = {a["name"]: a["limit"] for a in agents}
    choice = None
    if paired:
        recommendation = router.pair(
            used, limits=limits, reserves=costs, remaining=budget, task=ledger.ws.key, **options
        )
        choice = Plan(**recommendation["policy"])
    reserved = 0.0
    first_seconds = None
    prior = {}
    timed_out = None
    for r in ledger.runs():
        if r["run"].startswith(prefix):
            if (
                not r["outcome"]
                or r["outcome"].get("status") == "interrupted"
                or not r["outcome"].get("terminal")
            ):
                raise ValueError(
                    "interrupted external run, inspect effects before editing the plan"
                )
            if r["outcome"].get("status") == "timeout":
                timed_out = r["run"]
            if choice and not prior:
                if r["agent"] != choice.first or not r["outcome"].get("independent"):
                    raise ValueError("the proposed first attempt differs from the recorded plan")
                first_seconds = r["outcome"]["elapsed"]
            prior[r["agent"]] = r["usd"]
            used[r["agent"]] += 1
            reserved += costs[r["agent"]]
    history = []
    while True:
        result, out = recover(
            ledger,
            budget=search_budget,
            method=method,
            reuse=True,
            policy=policy,
            experience=experience,
            coverage=coverage,
            propagate=plan.get("propagate", False),
            compose=plan.get("compose", False),
        )
        step = {
            "result": str(out),
            "status": result["status"],
            "search": {
                "attempts": result["attempts"],
                "test_processes": result["cost"]["test_processes"],
                "test_wall_seconds": result["cost"]["test_wall_seconds"],
            },
        }
        history.append(step)
        if not result["residual"] or result["status"] == "inconclusive":
            break
        if timed_out and plan.get("on_timeout") != "continue":
            step["inspect_timeout"] = timed_out
            break
        if router is None:
            agent = _select(agents, used, result["residual"]["missing"], budget - reserved)
        elif choice:
            if sum(used.values()) >= 2:
                break
            selected = choice.after_failure(first_seconds) if prior else choice.first
            step["routing"] = {**recommendation, "next": selected}
            agent = next((a for a in agents if a["name"] == selected), None)
        else:
            left = horizon - sum(used.values())
            if left <= 0:
                break
            if not prior and options.get("first"):
                selected = options["first"]
            else:
                failed = {k: (v if options.get("adapt_spend") else None) for k, v in prior.items()}
                recommendation = router.advise(
                    used,
                    failed=failed,
                    family=options.get("family"),
                    loss_usd=options.get("loss_usd", 2),
                    horizon=left,
                    reserves=costs,
                    remaining=max(0, budget - reserved),
                    task=ledger.ws.key,
                )
                step["routing"] = recommendation
                selected = recommendation["next"]
            agent = next((a for a in agents if a["name"] == selected), None)
        if not agent:
            break
        name = agent["name"]
        if used[name] >= limits[name] or reserved + costs[name] > budget + 1e-9:
            raise ValueError("agent action exceeds the authorized plan")
        step["handoff"] = {}
        tree, task = resume_point(
            ledger,
            out / "next.json",
            example_bytes=agent.get("example_bytes", 0),
            charges=step["handoff"],
        )
        if choice:
            # The repeat estimator assumes a clean start for each draw.
            tree, task = None, None
        run = f"{prefix}{sum(used.values()) + 1}"
        reserved += agent["reserve_usd"]
        used[name] += 1
        prior[name] = agent.get("usd")
        step.update(agent=name, run=run)
        outcome = capture(
            ledger,
            run,
            agent["argv"],
            agent=name,
            usd=agent.get("usd"),
            timeout=agent["timeout"],
            tree=tree,
            task=task,
            inherit=agent.get("inherit", ()),
            interval=agent.get("interval", 0.25),
            meter=agent.get("meter"),
            feedback=agent.get("feedback", 0),
            coverage=bool(agent.get("feedback") and coverage),
        )
        step["exit"] = outcome["exit"]
        if "feedback" in outcome:
            step["feedback"] = outcome["feedback"]
        if "demonstrations" in outcome:
            step["demonstrations"] = outcome["demonstrations"]
        if outcome["status"] == "timeout":
            timed_out = run
        if choice and sum(used.values()) == 1:
            first_seconds = outcome["elapsed"]
    return {
        "history": history,
        "invocation": _invocation(history, ledger.runs(), begin),
        "reserved_usd": reserved,
        "calls": used,
        "solved": result["winner"] is not None or result["status"] == "already_passes",
    }
