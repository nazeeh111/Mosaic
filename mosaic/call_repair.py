"""Reconstruct and verify a conditional branch from failed unittest or pytest calls."""

from __future__ import annotations

import json
import math
import re
import secrets
import time
from pathlib import Path

from .audit import _read, _require, _same, validated
from .call_facts import WIDTH
from .call_plan import choose, unpack
from .call_source import render
from .challenge_inputs import identify
from .combine import eligible, frame, save_files
from .execution import _checked, _unique, evaluate
from .workspace import canonical, digest, read_tree

PROBE = Path(__file__).with_name("call_probe.py")
CAP = 12


def probe_id():
    return digest(
        [digest(PROBE.with_name(name).read_bytes()) for name in ("call_probe.py", "call_facts.py")]
    )


def adapter(ws):
    argv = ws.spec.get("probe", {}).get("argv", [])
    if (
        ws.spec.get("checks")
        or argv[:3] != ["{python}", "-I", "-B"]
        or argv[3:4] not in (["{unittest}"], ["{pytest}"])
        or ws.spec["probe"].get("distance")
        or len(ws.names) > 256
    ):
        raise ValueError("use a bundled unittest or pytest probe with at most 256 checks")
    return argv


def observe(ws, tree, call, params, fp, salt):
    path, _, name = call.rpartition(":")
    argv = adapter(ws)
    command = [*argv[:3], str(PROBE), argv[3][1:-1], name, canonical(params), *argv[4:]]
    request = canonical({"names": ws.names, "paths": [path]})
    if len(request.encode()) > 64000:
        raise ValueError("test roster exceeds 64 KB")
    with ws.checkout(tree) as root:
        response = _checked(
            ws,
            fp,
            root,
            command,
            env={"MOSAIC_COVERAGE": request, "MOSAIC_CALL_SALT": salt},
            output_limit=2_000_000,
        )
        if (
            response["status"] != "exit"
            or response["exit"]
            or response["truncated"]
            or read_tree(root, ws.base) != tree
        ):
            raise ValueError(
                "could not profile the function. Check the test runner and the 2048-call limit"
            )
        result = json.loads(response["stdout"], object_pairs_hook=_unique)
    checks = result["checks"]
    _require(
        set(checks) == set(ws.names) and all(type(v) is bool for v in checks.values()),
        "profiled tests",
    )
    passed = sum(1 << i for i, n in enumerate(ws.names) if checks[n])
    return {"passed": passed, "facts": result["hits"], "elapsed": response["elapsed"]}


def candidates(ledger, report, space, call):
    ws = ledger.ws
    scores = {r["tree"]: r["passed"] for r in report["trace"] if not r.get("unknown")}
    ids = list(eligible(ws, report, space))
    if call is None:
        choices = set()
        for oid in ids[:CAP]:
            try:
                name, _ = identify([ws.base, ledger.tree(oid)], None)
            except ValueError:
                continue
            choices.add(name)
        if len(choices) != 1:
            raise ValueError(
                "name the shared top-level function with mosaic combine path.py:name --by-call"
            )
        call = choices.pop()
    path, name, signature, body = frame(ws, call)
    if not 1 <= len(signature[3]) <= WIDTH:
        raise ValueError("expected one to six positional parameters")
    versions = []
    omitted = []
    for oid in dict.fromkeys([*ids, digest(ws.base)]):
        if len(versions) >= CAP or scores.get(oid) in (None, ws.target):
            omitted.append(oid)
            continue
        tree = ledger.tree(oid)
        try:
            source = body(tree)
        except ValueError:
            omitted.append(oid)
            continue
        versions.append((oid, scores[oid], source))
    if not versions:
        raise ValueError("no compatible failed functions with complete observations")
    return call, path, signature, body, versions, omitted


def alignment(rows):
    """Replace ephemeral call digests with local arbitrary class labels.

    A full digest never goes in a receipt. Equal labels identify a shared
    test, invocation ordinal, argument tuple and observed scalar return.
    """
    lookup = {}
    for i, row in enumerate(rows):
        for label in row["classes"]:
            if label:
                lookup[label] = lookup.get(label, 0) | (1 << i)

    def matches(row):
        values = row["classes"]
        _require(
            len(values) == sum(n for _, n in row["facts"]["visits"])
            and all(type(v) is int and 0 <= v <= 100000 for v in values),
            "agreement classes",
        )
        result = [0] * len(rows)
        for k, v in enumerate(values):
            same = lookup.get(v, 0)
            for i in range(len(rows)):
                if same >> i & 1:
                    result[i] |= 1 << k
        return result

    return matches


def experiment(ledger, parent, call, budget, measure, extra=None):
    """Replay exactly the same decisions with live or recorded measurements."""
    ws = ledger.ws
    _require(type(budget) is int and 0 <= budget <= 16, "use a trial budget from 0 to 16")
    report, space = parent
    call, path, signature, body, versions, omitted = candidates(ledger, report, space, call)
    params = signature[3]
    traces = []
    quality = {}
    bodies = []
    initial = [measure(ledger.tree(oid), "input", call, params) for oid, _, _ in versions]
    matches = alignment(initial)
    for i, (oid, passed, source) in enumerate(versions):
        tree = ledger.tree(oid)
        row = initial[i]
        _require(passed == row["passed"], "input verdict drift")
        trace = unpack(
            params,
            len(ws.names),
            row["facts"],
            passed,
            {"when": [], "yes": i, "no": i},
            matches(row),
        )
        traces.append(trace)
        bodies.append(source)
        quality[i] = (len(ws.names) - passed.bit_count(), 0, len(tree[path].encode()), oid)
    decisions = []
    result = {
        "call": call,
        "programs": [k for k, _, _ in versions],
        "excluded": omitted,
        "decisions": decisions,
    }
    for trial in range(budget + 1):
        decision = choose(params, ws.names, traces, quality)
        decisions.append(decision)
        route = decision["proposal"]
        if not route or trial == budget:
            break
        text = render(signature, bodies, route)
        tree = {**ws.base, path: text}
        row = measure(tree, "trial", call, params)
        trace = unpack(params, len(ws.names), row["facts"], row["passed"], route, matches(row))
        traces.append(trace)
        if row["passed"] == ws.target:
            _require(extra is None, "unexpected contributor")
            failed = {
                r["tree"]
                for r in report["trace"]
                if r["passed"] not in (None, ws.target) and not r.get("unknown")
            }
            pool = {s["tree"] for s in report["snapshots"]}
            result.update(
                tree=digest(tree),
                status="passed",
                new_over_failed_pool=bool(
                    pool
                    and pool <= failed
                    and digest(tree) not in pool
                    and not space.matches_excerpt(tree)
                ),
                contributors=[versions[route[k]][0] for k in ("yes", "no")],
            )
            return result, tree
    job = decision["specialist"]
    if extra is None:
        return {**result, "status": "budget" if route else "missing"}, None
    idx = job["fallback"]
    oid, prior, _ = versions[idx]
    current = measure(ledger.tree(oid), "recheck", call, params)
    _require(
        current["passed"] == prior and _same(current["facts"], initial[idx]["facts"]),
        "fallback changed, recompute the task",
    )
    bodies.append(body(extra))
    tree = {**ws.base, path: render(signature, bodies, job)} if job["when"] else extra
    row = measure(tree, "contribution", call, params)
    passed = row["passed"] == ws.target
    status = "passed" if passed else "rejected"
    return {
        **result,
        "status": status,
        "contribution": digest(extra),
        "failed": [n for i, n in enumerate(ws.names) if not row["passed"] >> i & 1],
    }, tree if passed else None


def source(ledger, key):
    adapter(ledger.ws)
    ledger.report(key)
    _, report, space, task = validated(ledger, ledger.state / "results" / key / "report.json")
    if not task or report["status"] not in ("budget", "exhausted", "no_proposal", "time_limit"):
        raise ValueError("first run recovery and obtain a stable unsuccessful result")
    return report, space


def confirm(ledger, fp, tree, entry):
    ws = ledger.ws
    patch = ws.patch(tree)
    for _ in range(2):
        rec = evaluate(ws, tree, patch=patch, fingerprint=fp)
        seq = ledger.measure(tree, fp, rec)
        if (
            rec["error"]
            or rec.get("unknown")
            or ledger.contradiction(entry["tree"], fp, rec["passed"])
        ):
            raise ValueError("inconclusive or inconsistent branch test")
        entry["runs"].append({"evidence": seq, "record_digest": digest(rec)})
        _require(
            entry.setdefault("passed", rec["passed"]) == rec["passed"],
            "ordinary and traced checks differ",
        )
        if rec["passed"] != ws.target:
            break


def collect(ledger, fp, tree, role, call, params, salt):
    ws = ledger.ws
    entry = {"tree": digest(tree), "role": role, "runs": []}
    if role != "contribution":
        entry.update(observe(ws, tree, call, params, fp, salt))
        if role == "recheck":
            entry["facts"].pop("tokens")
    if role != "input":
        confirm(ledger, fp, tree, entry)
    if ledger.contradiction(entry["tree"], fp, entry["passed"]):
        raise ValueError("earlier results disagree. Check the test environment")
    return entry


def summarize(ledger, fp, records, reused):
    ws = ledger.ws
    seconds = 0.0
    tests = profiles = last = 0
    for j, row in enumerate(records):
        fresh = j >= reused
        if row["role"] != "contribution":
            duration = row["elapsed"]
            _require(
                type(duration) in (int, float) and math.isfinite(duration) and duration >= 0,
                "profile time",
            )
            if fresh:
                profiles += 1
                seconds += duration
        count = 0 if row["role"] == "input" else 1 + int(row["passed"] == ws.target)
        _require(len(row["runs"]) == count, "confirmation count")
        for item in row["runs"]:
            _require(
                type(item["evidence"]) is int and item["evidence"] > last, "confirmation order"
            )
            last = item["evidence"]
            r = ledger.evidence(row["tree"], fp, item)
            _require(
                not r["error"]
                and not r.get("unknown")
                and len(r["commands"]) == 1
                and set(r["checks"]) == set(ws.names)
                and all(type(v) is bool for v in r["checks"].values())
                and sum(1 << i for i, n in enumerate(ws.names) if r["checks"][n])
                == r["passed"]
                == row["passed"],
                "confirmation",
            )
            if fresh:
                seconds += r["elapsed"]
                tests += 1
    return {
        "profiles": profiles,
        "test_processes": tests,
        "processes": profiles + tests,
        "measured_seconds": seconds,
        "reused_records": reused,
        "recovery_model_calls": 0,
    }


def outputs(ledger, report, solution, extra):
    state = ledger.state
    folder = state / "branches" / digest(report)[:20]
    files = {"report.json": (canonical(report) + "\n").encode()}
    info = {"receipt": str(folder / "report.json")}
    if extra is not None:
        path = report["call"].rpartition(":")[0]
        files["contribution.py"] = extra[path].encode()
    if solution is not None:
        _require(ledger.ws.admissible(solution), "inadmissible solution")
        files["solution.patch"] = ledger.ws.patch(solution)
        info["patch"] = str(folder / "solution.patch")
    elif report["status"] in ("missing", "budget"):
        decision = report["decisions"][-1]
        job = decision["specialist"]
        condition = job["condition"] if job["yes"] == -1 else "not (" + job["condition"] + ")"
        cmd = [
            "mosaic",
            "--state",
            str(state),
            "combine",
            report["call"],
            "--by-call",
            "--request",
            folder.name,
            "--worktree",
            ".",
        ]
        task = {
            "call": report["call"],
            "use_your_body_when": condition,
            "fallback_tree": report["programs"][job["fallback"]],
            "fix": job["fix"],
            "preserve": job["preserve"],
            "affected_on_fallback": job["affected"],
            "minimum_observed_checks": len(job["affected"]),
            "untried": decision["remaining"],
            "check": cmd,
            "instruction": "Edit only this function body. Mosaic uses it under the condition and keeps the measured fallback elsewhere. All original checks must pass.",
        }
        files["next.json"] = (canonical(task) + "\n").encode()
        info.update(next=str(folder / "next.json"), check=cmd, condition=condition)
    return folder, files, info


def replay(ledger, path):
    path = Path(path).resolve()
    data = _read(path)
    folder = path.parent
    _require(
        path.name == "report.json"
        and folder.parent == ledger.state / "branches"
        and folder.name == digest(data)[:20]
        and _same(data["version"], 1),
        "branch receipt",
    )
    parent = source(ledger, data["parent"])
    rows = data["records"]
    request = data["request"]
    extra = None
    reused = 0
    if request is not None:
        _require(
            re.fullmatch(r"[0-9a-f]{20}", request) and request != folder.name, "specialist request"
        )
        old = _read(folder.parent / request / "report.json")
        _require(
            old["request"] is None
            and digest(old)[:20] == request
            and old["parent"] == data["parent"]
            and old["status"] in ("budget", "missing")
            and old["call"] == data["call"]
            and old["budget"] == data["budget"],
            "wrong request",
        )
        reused = len(old["records"])
        _require(_same(rows[:reused], old["records"]), "unrelated original trials")
        filename = data["call"].rpartition(":")[0]
        extra = {**ledger.ws.base, filename: (folder / "contribution.py").read_bytes().decode()}
    seen = 0

    def measure(tree, role, call, params):
        nonlocal seen
        _require(
            seen < len(rows) and rows[seen]["role"] == role and rows[seen]["tree"] == digest(tree),
            "trial order",
        )
        seen += 1
        return rows[seen - 1]

    result, tree = experiment(ledger, parent, data["call"], data["budget"], measure, extra)
    _require(seen == len(rows), "unreported trial")
    charge = summarize(ledger, parent[0]["fingerprint"], rows, reused)
    _require(_same(data["trials"], sum(r["role"] == "trial" for r in rows)), "trial count")
    metadata = {
        "version",
        "request",
        "parent",
        "budget",
        "cost",
        "probe",
        "records",
        "seconds",
        "trials",
    }
    _require(
        _same(result, {k: v for k, v in data.items() if k not in metadata})
        and _same(charge, data["cost"])
        and re.fullmatch(r"[0-9a-f]{64}", data["probe"])
        and math.isfinite(data["seconds"])
        and data["seconds"] >= 0,
        "branch decision or accounting",
    )
    _, files, _ = outputs(ledger, data, tree, extra)
    _require(
        all(
            not (folder / name).is_symlink() and (folder / name).read_bytes() == value
            for name, value in files.items()
        )
        and all(
            not (folder / name).exists()
            for name in {"solution.patch", "next.json", "contribution.py"} - files.keys()
        ),
        "branch files",
    )
    return data


def audit(ledger, path):
    record = replay(ledger, path)
    return {
        "consistent": True,
        "decision_replay": True,
        "status": record["status"],
        "report": record["parent"],
        "programs": len(record["programs"]),
        "trials": sum(q["role"] == "trial" for q in record["records"]),
        "checks": len(ledger.ws.names),
    }


def reuse_pass(ledger, oid, call, report):
    """On repeat invocations replay the proof and test the old patch twice."""
    ws = ledger.ws
    fp = report["fingerprint"]
    for path in sorted((ledger.state / "branches").glob("*/report.json")):
        raw = _read(path)
        if raw.get("tree") != oid or raw.get("request") or call not in (None, raw.get("call")):
            continue
        data = replay(ledger, path)
        before = ledger.report(data["parent"])
        if before["fingerprint"] != fp or [s["tree"] for s in before["snapshots"]] != [
            s["tree"] for s in report["snapshots"]
        ]:
            continue
        tree = ledger.tree(oid)
        checked = {"tree": oid, "role": "contribution", "runs": []}
        confirm(ledger, fp, tree, checked)
        _require(checked["passed"] == ws.target, "previous patch no longer passes")
        _, _, info = outputs(ledger, data, tree, None)
        summary = {k: v for k, v in data.items() if k != "records"}
        return {
            **summary,
            **info,
            "reused": True,
            "trials": 0,
            "confirmations": checked["runs"],
            "cost": summarize(ledger, fp, [checked], 0),
        }
    return None


def repair(ledger, call, budget=None, request=None, worktree=None):
    start = time.monotonic()
    ws = ledger.ws
    key = ledger.latest()
    if not key:
        raise ValueError("first run recovery")
    parent = source(ledger, key)
    report = parent[0]
    fp = report["fingerprint"]
    prev = [{k: v for k, v in s.items() if k != "mask"} for s in report["snapshots"]]
    code = probe_id()

    def fresh():
        ws.require_fingerprint(fp)
        if not ledger.current(key, prev) or probe_id() != code:
            raise ValueError("the recorded work changed. Run recovery again")

    fresh()
    found = ledger.observed_success(fp)
    if found:
        if request is None and worktree is None:
            previous = reuse_pass(ledger, found, call, report)
            if previous:
                fresh()
                return {**previous, "seconds": time.monotonic() - start}
        raise ValueError(
            f"a pass was already recorded. Verify it with mosaic verify --tree {found} --repeat 2"
        )
    if (worktree is None) != (request is None):
        raise ValueError("check an implementation using the command in next.json")
    rows = []
    extra = None
    if request is not None:
        if not re.fullmatch(r"[a-f0-9]{20}", request):
            raise ValueError("invalid request identity")
        previous = replay(ledger, ledger.state / "branches" / request / "report.json")
        _require(
            previous["request"] is None
            and previous["status"] in ("budget", "missing")
            and previous["parent"] == key
            and previous["probe"] == code
            and previous["call"] == call
            and budget in (None, previous["budget"]),
            "stale request",
        )
        rows = previous["records"][:]
        budget = previous["budget"]
        extra = read_tree(worktree, ws.base)
        for row in rows:
            if ledger.contradiction(row["tree"], fp, row["passed"]):
                raise ValueError("earlier measurements disagree with this request")
    reused = len(rows)
    if budget is None:
        budget = 6
    cursor = 0
    salt = secrets.token_hex(32)
    classes = {}

    def measure(tree, role, target, params):
        nonlocal cursor
        if cursor < reused:
            r = rows[cursor]
            _require(r["tree"] == digest(tree) and r["role"] == role, "changed request")
        else:
            r = collect(ledger, fp, tree, role, target, params, salt)
            if role in ("trial", "input"):
                tokens = r["facts"].pop("tokens")
                r["classes"] = [
                    classes.setdefault(t, len(classes) + 1) if t is not None else 0 for t in tokens
                ]
            rows.append(r)
        cursor += 1
        return r

    result, solution = experiment(ledger, parent, call, budget, measure, extra)
    fresh()
    if extra is not None and read_tree(worktree, ws.base) != extra:
        raise ValueError("contribution changed")
    evidence = {
        **result,
        "parent": key,
        "budget": budget,
        "version": 1,
        "request": request,
        "records": rows,
        "probe": code,
        "trials": sum(row["role"] == "trial" for row in rows),
        "cost": summarize(ledger, fp, rows, reused),
        "seconds": time.monotonic() - start,
    }
    folder, files, info = outputs(ledger, evidence, solution, extra)
    save_files(folder, files)
    audit(ledger, folder / "report.json")
    return {**{k: v for k, v in evidence.items() if k != "records"}, **info}


def describe(report):
    from shlex import join

    step = report["decisions"][-1]
    lines = [
        f"{report['call']} · {len(report['programs'])} versions · {step['partitions']} splits",
        f"The traces ruled out {step['blocked']} of {step['pairs']} branch choices.",
    ]
    if "patch" in report:
        if report.get("reused"):
            lines.append("Verified the saved patch again without repeating the search.")
        route = step["specialist"] if "contribution" in report else step["proposal"]
        lines.extend(
            [
                "The patch passed the original checks twice. Review the condition and its domain.",
                "Condition  " + route["condition"],
                join(["git", "apply", "--stat", report["patch"]]),
            ]
        )
    elif "next" in report:
        job = step["specialist"]
        if step["remaining"]:
            lines.append("The budget ended with untried choices.")
        lines.extend(
            [
                "Implement the function for calls where " + report["condition"] + ".",
                f"This branch reaches {len(job['affected'])} checks on the recorded fallback.",
                "Task saved in " + report["next"],
                join(report["check"]),
            ]
        )
    else:
        lines.append("The combined contribution failed " + str(len(report["failed"])) + " checks.")
    lines.append("Evidence saved in " + report["receipt"])
    return "\n".join(lines)
