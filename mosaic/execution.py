"""Execute reviewed local commands. A temporary copy is not a sandbox."""

from __future__ import annotations

import contextlib
import json
import os
import signal
import subprocess
import tempfile
import time
import uuid
from pathlib import Path

from . import demonstrations
from .adapters import codex_usage
from .distance import LIMIT, vector
from .workspace import Workspace, canonical, digest, expand, git, read_tree, resolve, validate_tree
from .worktrees import staged

MAX_OUTPUT = 65536


def _tail(file, limit=MAX_OUTPUT):
    size = file.tell()
    file.seek(max(0, size - limit))
    return file.read().decode(errors="replace"), size > limit


def _stop(proc):
    with contextlib.suppress(ProcessLookupError):
        if os.name == "posix":
            os.killpg(proc.pid, signal.SIGKILL)
        else:
            proc.kill()
    proc.wait()


def execute(
    root,
    argv,
    timeout,
    *,
    env=None,
    observe=None,
    interval=0.25,
    meter=None,
    output_limit=MAX_OUTPUT,
):
    """Keep subprocess output out of memory, even for very noisy compilers."""
    start = time.monotonic()
    home = root.parent
    proc_env = {
        "PATH": os.environ.get("PATH", os.defpath),
        "PYTHONDONTWRITEBYTECODE": "1",
        "GIT_CEILING_DIRECTORIES": str(home),
        "PYTHONNOUSERSITE": "1",
        "PYTHONHASHSEED": "0",
        "LANG": "C.UTF-8",
        "LC_ALL": "C",
        "TZ": "UTC",
        "HOME": str(root),
    }
    proc_env.update(env or {})
    argv = expand(argv)
    status = "exit"
    with tempfile.TemporaryFile(dir=home) as out, tempfile.TemporaryFile(dir=home) as err:
        try:
            proc = subprocess.Popen(
                argv,
                cwd=root,
                env=proc_env,
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=err,
                start_new_session=True,
            )
        except OSError as exc:
            return {
                "status": "error",
                "exit": None,
                "elapsed": time.monotonic() - start,
                "stderr": str(exc),
                "stdout": "",
                "truncated": False,
            }
        try:
            while True:
                left = timeout - (time.monotonic() - start)
                if left <= 0:
                    status = "timeout"
                    _stop(proc)
                    break
                try:
                    proc.wait(timeout=min(left, interval) if observe else left)
                    break
                except subprocess.TimeoutExpired:
                    if observe:
                        observe()
        finally:
            if proc.poll() is None:
                _stop(proc)
        usage = codex_usage(out) if meter == "codex" else None
        stdout, t1 = _tail(out, output_limit)
        stderr, t2 = _tail(err, 4096)
    return {
        "status": status,
        "exit": proc.returncode,
        "elapsed": time.monotonic() - start,
        "stdout": stdout,
        "stderr": stderr,
        "truncated": t1 or t2,
        "usage": usage,
    }


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate check name")
    return obj


def _checked(ws, identity, root, argv, **options):
    """Compare against the same pinned environment on both sides of each command."""
    ws.require_fingerprint(identity)
    command = execute(root, argv, ws.spec.get("timeout", 30), **options)
    ws.require_fingerprint(identity)
    return command


def profile(ws, tree, *, fingerprint=None):
    """Collect an optional hint. Ordinary measurements remain authoritative."""
    probe = ws.spec["probe"]
    request = canonical({"names": probe["names"], "paths": ws.spec["paths"]})
    if len(request.encode()) > 64_000:
        raise ValueError("coverage request exceeds 64 KB")
    start = time.monotonic()
    error = None
    checks = {}
    hits = {}
    with ws.checkout(tree) as root:
        command = _checked(
            ws,
            fingerprint or ws.fingerprint(),
            root,
            probe["argv"],
            env={"MOSAIC_COVERAGE": request},
            output_limit=4_000_000,
        )
        try:
            if command["status"] != "exit" or command["exit"] or command["truncated"]:
                raise ValueError("profile unavailable or truncated")
            if read_tree(root, ws.base) != tree:
                raise ValueError("profiler modified an editable source")
            reply = json.loads(command["stdout"], object_pairs_hook=_unique)
            if not isinstance(reply, dict) or set(reply) != {"checks", "hits"}:
                raise ValueError("expected a coverage response with checks and hits")
            values = reply["checks"]
            if (
                not isinstance(values, dict)
                or set(values) != set(probe["names"])
                or any(type(v) is not bool for v in values.values())
            ):
                raise ValueError("wrong profiled checks")
            if not isinstance(reply["hits"], dict) or reply["hits"].keys() - tree.keys():
                raise ValueError("unexpected coverage paths")
            for path, lines in reply["hits"].items():
                length = len((tree[path] or "").splitlines())
                if not isinstance(lines, dict) or any(
                    not n.isascii()
                    or not n.isdecimal()
                    or not 1 <= int(n) <= length
                    or str(int(n)) != n
                    or type(mask) is not int
                    or not 0 < mask < 1 << len(values)
                    for n, mask in lines.items()
                ):
                    raise ValueError("invalid line or coverage mask")
            checks, hits = values, reply["hits"]
        except (ValueError, OSError, RecursionError) as exc:
            error = str(exc)
    command["stdout"] = digest(command["stdout"])
    return {
        "checks": checks,
        "hits": hits,
        "error": error,
        "commands": [command],
        "elapsed": time.monotonic() - start,
    }


def evaluate(
    ws, tree, *, patch=None, lazy=False, observed=None, fingerprint=None, focus=None, scopes=None
):
    """Execute the contract. Absence of evidence never counts as a failure bit."""
    checks = ws.spec.get("checks", {})
    fingerprint = fingerprint or ws.fingerprint()
    results = dict(observed or {})
    comparison = None
    source_errors = None
    hints = None
    evidence = []
    start = time.monotonic()
    error = None
    if patch is not None and ws.apply(patch) != tree:
        raise ValueError("exported patch changes a different tree")
    commands = [(None, ws.spec["probe"]["argv"])] if "probe" in ws.spec else []
    if focus is not None and observed is None:
        raise ValueError("only previously deferred checks may be requested")
    if observed is not None:
        missing = set(ws.names) - results.keys()
        if not missing or not missing <= set(ws.spec["defer"]) or False not in results.values():
            raise ValueError("expected a partially measured failed trial")
        commands = []
        if focus is not None:
            if focus not in missing:
                raise ValueError("unknown or already measured check")
            missing = {focus}
        checks = {name: checks[name] for name in missing}
    later = set(ws.spec.get("defer", ())) if lazy else set()
    isolated = ws.spec.get("isolate", {})
    shared = {}
    commands.extend((n, checks[n]) for n in sorted(checks, key=lambda n: (n in later, n)))
    for name, cmd in commands:
        if name in later and False in results.values():
            break
        view = tree
        if name in isolated:
            # Physically restore all other paths. Coverage alone cannot establish equivalence.
            part = {p: tree[p] for p in isolated[name]}
            key = digest(part)
            if lazy and scopes is not None and (name, key) in scopes:
                results[name], shared[name] = scopes[name, key]
                continue
            view = {**ws.base, **part}
        with ws.checkout(view) as root:
            compare = (
                name is None
                and cmd[:3] == ["{python}", "-I", "-B"]
                and cmd[3:4] in (["{unittest}"], ["{pytest}"])
                and not ws.spec["probe"].get("distance")
            )
            options = {"env": {"MOSAIC_ASSERTIONS": "1"}} if compare else {}
            info = _checked(ws, fingerprint, root, cmd, **options)
            info["check"] = name
            if name in isolated:
                info["scope"] = key
            try:
                if read_tree(root, ws.base) != view:
                    raise ValueError("checker modified an editable source")
                if info["status"] != "exit":
                    raise ValueError(f"command {info['status']}")
                if name is None:
                    if info["exit"] != 0 or info["truncated"]:
                        raise ValueError("batch probe crashed or exceeded the output limit")
                    result = json.loads(info["stdout"], object_pairs_hook=_unique)
                    if (
                        compare
                        and len(cmd) >= 7
                        and cmd[-2] == "--source-errors"
                        and isinstance(result, dict)
                        and set(result) == {"checks", "source_errors"}
                        and isinstance(result["checks"], dict)
                    ):
                        result, source_errors = result["checks"], result["source_errors"]
                        if (
                            not isinstance(source_errors, dict)
                            or not source_errors
                            or not all(
                                result.get(test) is False
                                and isinstance(where, list)
                                and len(where) == 3
                                and isinstance(where[0], str)
                                and where[0] in tree
                                and type(where[1]) is int
                                and where[1] > 0
                                and isinstance(where[2], str)
                                and where[2].isidentifier()
                                for test, where in source_errors.items()
                            )
                        ):
                            raise ValueError("invalid source failure")
                    if (
                        compare
                        and isinstance(result, dict)
                        and set(result) == {"checks", "comparison"}
                        and isinstance(result["checks"], dict)
                    ):
                        result, data = result["checks"], result["comparison"]
                        if (
                            isinstance(data, list)
                            and len(data) == 3
                            and all(isinstance(x, str) for x in data[:2])
                            and result.get(data[0]) is False
                            and len(data[1]) == 64
                            and isinstance(data[2], list)
                            and 2 <= len(data[2]) <= 256
                            and all(type(x) is int and 0 <= x <= LIMIT for x in data[2])
                            and any(data[2])
                        ):
                            comparison = data
                    if ws.spec["probe"].get("distance"):
                        if not isinstance(result, dict) or set(result) - {"distance"} != {"checks"}:
                            raise ValueError("expected checks and optional distance hints")
                        hints = result.get("distance")
                        result = result["checks"]
                    if (
                        not isinstance(result, dict)
                        or set(result) != set(ws.spec["probe"]["names"])
                        or any(type(v) is not bool for v in result.values())
                    ):
                        raise ValueError("expected exactly one boolean per obligation")
                    results.update(result)
                elif info["exit"] in (0, 1):
                    results[name] = info["exit"] == 0
                else:
                    raise ValueError(f"unexpected check exit {info['exit']}")
            except (OSError, ValueError) as exc:
                error = str(exc)
            info["stdout"] = info["stdout"][-4096:]
            evidence.append(info)
        if error:
            break
    passed = None if error else sum(1 << i for i, n in enumerate(ws.names) if results.get(n))
    unknown = 0 if error else sum(1 << i for i, n in enumerate(ws.names) if n not in results)
    if shared:
        ws.require_fingerprint(fingerprint)
    return {
        "passed": passed,
        "unknown": unknown,
        "error": error,
        "checks": results,
        **({"comparison": comparison} if comparison and not error else {}),
        **({"source_errors": source_errors} if source_errors and not error else {}),
        **(
            {"distance": vector(hints, ws.spec["probe"]["names"], results)}
            if not error and observed is None and ws.spec.get("probe", {}).get("distance")
            else {}
        ),
        "commands": evidence,
        **({"shared": shared} if shared else {}),
        "elapsed": time.monotonic() - start,
    }


def _commits(ledger, run, root, anchor, metadata, seen, limit, start):
    """Read abandoned commits only from the private worker's own HEAD history."""
    stats = {"captured": 0, "skipped": 0, "truncated": False, "unavailable": False}
    errors = (OSError, ValueError, subprocess.TimeoutExpired)
    try:
        if not os.path.samestat(metadata, (root / ".git").lstat()):
            raise ValueError("working repository replaced")
        raw = git(
            root,
            "--no-replace-objects",
            "reflog",
            "show",
            "--max-count=130",
            "--format=%H %P",
            "HEAD",
        )
        history = [line.split() for line in raw.decode("ascii").splitlines()]
        if not history or any(not item for item in history):
            raise ValueError("no local history")
    except errors:
        stats["unavailable"] = True
        return stats
    stats["truncated"] = len(history) > 129
    ancestors = {anchor}
    size = 0
    for commit, *parents in reversed(history[:129]):
        if commit in ancestors:
            continue
        if not parents or parents[0] not in ancestors:
            stats["skipped"] += 1
            continue
        ancestors.add(commit)
        if stats["captured"] >= limit:
            stats["skipped"] += 1
            continue
        try:
            # Support files, tests and dependencies stay pinned to the task.
            version = Workspace(root, ledger.state, commit, {**ledger.ws.spec, "support": []})
        except errors:
            stats["skipped"] += 1
            continue
        oid = digest(version.base)
        if oid in seen:
            continue
        amount = sum(len((s or "").encode()) for s in version.base.values())
        if size + amount > 128_000_000:
            stats["skipped"] += 1
            continue
        size += amount
        ledger.record(run, "git-" + commit, version.base)
        seen.add(oid)
        stats["captured"] += 1
    if history[0][0] in ancestors:
        try:
            index = staged(root, anchor, start)
        except errors:
            stats["index"] = "unavailable"
        else:
            oid = digest(index)
            if oid not in seen:
                if stats["captured"] >= limit:
                    stats["index"] = "limit"
                    stats["skipped"] += 1
                else:
                    ledger.record(run, "staged", index)
                    stats["index"] = oid
    return stats


def checkpoint(label, *, request=None):
    """Queue immutable bytes locally, even if the parent ledger isn't writable."""
    if "MOSAIC_ROOT" not in os.environ or "MOSAIC_TASK" not in os.environ:
        raise ValueError("checkpoint must run inside a Mosaic worker")
    if not label.strip() or len(label) > 200:
        raise ValueError("checkpoint label must contain 1-200 characters")
    root = Path(os.environ["MOSAIC_ROOT"])
    events = root / ".mosaic" / "events"
    if events.parent.is_symlink() or events.is_symlink() or not events.is_dir():
        raise ValueError("missing worker event directory")
    paths = json.loads(os.environ["MOSAIC_TASK"])["paths"]
    tree = read_tree(root, paths)
    event = events / f"{time.time_ns()}-{uuid.uuid4().hex}.part"
    with event.open("x") as f:
        payload = {"label": label, "tree": tree}
        if request is not None:
            payload["request"] = request
        f.write(canonical(payload))
    event.rename(event.with_suffix(".json"))
    return {"tree": digest(tree), "label": label}


def capture(
    ledger,
    run,
    argv,
    *,
    tree=None,
    task=None,
    timeout=900,
    interval=0.25,
    agent=None,
    usd=None,
    inherit=(),
    limit=128,
    meter=None,
    feedback=0,
    coverage=False,
):
    """Sample changes and preserve the terminal state even on nonzero exit."""
    from . import feedback as live

    live.limit(feedback)
    if coverage and (not feedback or "probe" not in ledger.ws.spec):
        raise ValueError("live coverage requires feedback and a compatible batch probe")
    if not argv or timeout <= 0 or interval <= 0 or limit < 1:
        raise ValueError("agent argv, positive timeout, interval and capture limit required")
    ws = ledger.ws
    start = tree if tree is not None else ws.base
    prior = digest(start)
    seen = {prior}
    count = 0
    skipped = delivered = 0
    ledger.start_run(run, agent or Path(argv[0]).name, usd)
    result = {"status": "interrupted", "exit": None}
    try:
        with ws.worker_checkout(start) as root:
            anchor = resolve(root, "HEAD")
            metadata = (root / ".git").lstat()
            events = root / ".mosaic" / "events"
            events.mkdir(parents=True)
            with (root / ".git/info/exclude").open("a") as ignore:
                ignore.write("\n/.mosaic/\n")
            processed = set()
            # Match the ledger's per-run (label, tree) identity. A client
            # retry must not spend another slot, but parsing is still bounded.
            checkpoints = set()
            duplicate_events = 0
            event_decode_limit = 4 * limit

            lab = None

            def drain(*, closing=False):
                nonlocal prior, delivered, skipped, duplicate_events
                if events.parent.is_symlink() or events.is_symlink():
                    raise ValueError("worker replaced its event directory")
                for path in sorted(events.glob("*.json")):
                    if path.name in processed:
                        continue
                    processed.add(path.name)
                    if (
                        len(processed) > event_decode_limit
                        or path.is_symlink()
                        or not path.is_file()
                    ):
                        skipped += 1
                        continue
                    try:
                        event = json.loads(path.read_bytes())
                        value = validate_tree(event["tree"], ws.base)
                        label = event["label"]
                        if not isinstance(label, str) or not label.strip() or len(label) > 200:
                            raise ValueError("bad event label")
                    except (OSError, ValueError, TypeError, KeyError):
                        skipped += 1
                        continue
                    key = (label, digest(value))
                    query = event.get("request") if lab and not closing else None
                    if key in checkpoints:
                        duplicate_events += 1
                        if query:
                            lab.request(query, key[1])
                        prior = key[1]
                        continue
                    if delivered + count >= limit:
                        if query:
                            lab.request(query, key[1], rejected=True)
                        skipped += 1
                        continue
                    prior = ledger.record(run, "event-" + label, value)
                    checkpoints.add(key)
                    seen.add(prior)
                    delivered += 1
                    if query:
                        lab.request(query, prior)

            next_sample = time.monotonic() + interval
            held = None
            empty_polls = 0

            def observe():
                nonlocal prior, count, skipped, next_sample, held, empty_polls
                drain()
                if lab:
                    lab.deliver()
                    if time.monotonic() < next_sample:
                        return
                    next_sample = time.monotonic() + interval
                try:
                    current = read_tree(root, ws.base)
                except (OSError, ValueError):
                    skipped += 1
                    return
                candidate = digest(current)
                if prior == candidate:
                    held = None
                    return
                # A plain write truncates before filling the file. Wait for
                # a second poll only when the *entire* contribution is blanking
                # existing files. Never delay explicit events or terminal bytes.
                if held != candidate:
                    changed = [p for p in current if current[p] != start[p]]
                    if changed and all(start[p] and current[p] == "" for p in changed):
                        held = candidate
                        empty_polls += 1
                        return
                held = None
                if count + delivered >= limit:
                    skipped += 1
                    return
                count += 1
                prior = ledger.record(run, f"sample-{count}", current)
                seen.add(prior)

            examples = None
            if task and "demonstrations" in task:
                examples = demonstrations.stage(ledger, root, start, task["demonstrations"])
                task = {**task, "demonstrations": examples}
            prompt = {
                "goal": ws.spec["goal"],
                "paths": ws.spec["paths"],
                "checks": ws.names,
                "requires": ws.spec.get("requires", {}),
                "resume": task,
            }
            for option in ("support", "isolate"):
                if option in ws.spec:
                    prompt[option] = ws.spec[option]
            if feedback:
                prompt["feedback"] = {
                    "limit": feedback,
                    "trials": live.TRIALS,
                    **({"max_profiles": 4} if coverage else {}),
                    "timeout": timeout,
                    "instruction": "Use mosaic probe LABEL before a rewrite to test the edit and try combinations. A suggested patch is relative to the probed files.",
                }
            env = {k: os.environ[k] for k in inherit if k in os.environ}
            env.update(
                MOSAIC_STATE=str(ledger.state),
                MOSAIC_RUN=run,
                MOSAIC_ROOT=str(root),
                MOSAIC_TASK=json.dumps(prompt, ensure_ascii=False),
            )
            args = [env["MOSAIC_TASK"] if a == "{task}" else a for a in argv]
            if feedback:
                lab = live.Lab(
                    ledger,
                    events,
                    feedback,
                    coverage=coverage,
                    objective=(task or {}).get("progress"),
                )
            try:
                result = execute(
                    root,
                    args,
                    timeout,
                    env=env,
                    observe=observe,
                    interval=min(interval, 0.1) if feedback else interval,
                    meter=meter,
                )
                # Command transcripts can contain secrets. Store digests only.
                for key in ("stderr", "stdout"):
                    result[key + "_tail_digest"] = digest(result.pop(key))
            finally:
                try:
                    drain(closing=True)
                finally:
                    if lab:
                        result["feedback"] = lab.close()
                result.update(
                    samples=count,
                    deferred_empty_polls=empty_polls,
                    events=delivered,
                    duplicate_events=duplicate_events,
                    event_overflow=max(0, len(processed) - event_decode_limit),
                    skipped=skipped,
                    command_digest=digest(argv),
                    start_tree=digest(start),
                    independent=task is None and start == ws.base and not (lab and lab.jobs),
                )
                if examples is not None:
                    result["demonstrations"] = {**examples, **task["replay_cost"]}
                try:
                    terminal = read_tree(root, ws.base)
                    seen.add(digest(terminal))
                finally:
                    # A damaged terminal file must not erase a valid earlier commit.
                    clock = time.monotonic()
                    history = _commits(
                        ledger, run, root, anchor, metadata, seen, limit - count - delivered, start
                    )
                    history["seconds"] = time.monotonic() - clock
                    result["git_history"] = history
                    result["skipped"] += history["skipped"]
                result["terminal"] = ledger.record(run, "terminal", terminal)
    finally:
        if not result.get("terminal"):
            # Process exit alone does not establish the final workspace.
            result["status"] = "interrupted"
        ledger.finish_run(run, result)
    return result


def discover(
    repo,
    base,
    paths,
    goal,
    start,
    pattern,
    timeout,
    *,
    support=None,
    runner="unittest",
    source_errors=False,
):
    """Run discovery against the exact base and freeze its observed test IDs."""
    from .workspace import path_ok

    if (start != "." and not path_ok(start)) or (
        pattern is not None and (not pattern or "/" in pattern)
    ):
        raise ValueError("expected a relative test directory and file pattern")
    if runner not in ("unittest", "pytest"):
        raise ValueError("unknown test runner")
    argv = ["{python}", "-I", "-B", "{" + runner + "}", start]
    if runner == "unittest" or pattern is not None:
        argv.append(pattern or "test*.py")
    if source_errors:
        argv.extend(["--source-errors", canonical(paths)])
    spec = {
        "version": 1,
        "goal": goal,
        "timeout": timeout,
        "paths": paths,
        "probe": {"argv": argv, "names": ["pending"]},
    }
    if support is not None:
        spec["support"] = support
    with tempfile.TemporaryDirectory(prefix="mosaic-scan-") as temp:
        ws = Workspace(repo, Path(temp), base, spec)
        with ws.checkout() as root:
            reply = execute(root, argv, timeout)
            if reply["exit"] != 0 or reply["truncated"] or reply["status"] != "exit":
                raise ValueError(
                    "discovery failed: " + (reply["stderr"][-1200:] or reply["status"])
                )
            if read_tree(root, paths) != ws.base:
                raise ValueError("discovery modified a source file")
            result = json.loads(reply["stdout"], object_pairs_hook=_unique)
            if (
                not isinstance(result, dict)
                or not result
                or any(type(v) is not bool for v in result.values())
            ):
                raise ValueError("expected a nonempty test map")
            spec["probe"]["names"] = sorted(result)
    return spec
