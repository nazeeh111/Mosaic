"""Execute reviewed local commands. A temporary copy is not a sandbox."""

from __future__ import annotations

import contextlib
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from .adapters import codex_usage
from .workspace import digest, git, read_tree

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


def execute(root, argv, timeout, *, env=None, observe=None, interval=0.25, meter=None):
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
    argv = [
        sys.executable
        if a == "{python}"
        else str(Path(__file__).with_name("unittest_probe.py"))
        if a == "{unittest}"
        else a
        for a in argv
    ]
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
        stdout, t1 = _tail(out)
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


def evaluate(ws, tree, *, patch=None):
    """Execute the contract. Absence of evidence never counts as a failure bit."""
    checks = ws.spec.get("checks")
    results = {}
    evidence = []
    start = time.monotonic()
    error = None
    if patch is not None and ws.apply(patch) != tree:
        raise ValueError("exported patch changes a different tree")
    commands = [(n, checks[n]) for n in ws.names] if checks else [(None, ws.spec["probe"]["argv"])]
    for name, cmd in commands:
        with ws.checkout(tree) as root:
            info = execute(root, cmd, ws.spec.get("timeout", 30))
            info["check"] = name
            try:
                if read_tree(root, ws.base) != tree:
                    raise ValueError("checker modified an editable source")
                if info["status"] != "exit":
                    raise ValueError(f"command {info['status']}")
                if name is None:
                    if info["exit"] != 0 or info["truncated"]:
                        raise ValueError("batch probe crashed or exceeded the output limit")
                    result = json.loads(info["stdout"], object_pairs_hook=_unique)
                    if (
                        not isinstance(result, dict)
                        or set(result) != set(ws.names)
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
    passed = None if error else sum(1 << i for i, n in enumerate(ws.names) if results[n])
    return {
        "passed": passed,
        "error": error,
        "checks": results,
        "commands": evidence,
        "elapsed": time.monotonic() - start,
    }


def _agent_git(root):
    git(root, "init", "-q", "-b", "main")
    git(root, "add", "-f", "--", ".")
    git(
        root,
        "-c",
        "user.name=Mosaic",
        "-c",
        "user.email=local@localhost",
        "-c",
        "core.hooksPath=" + os.devnull,
        "commit",
        "-q",
        "--allow-empty",
        "-m",
        "Task starting state",
    )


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
):
    """Sample changes and preserve the terminal state even on nonzero exit."""
    if not argv or timeout <= 0 or interval <= 0 or limit < 1:
        raise ValueError("agent argv, positive timeout, interval and capture limit required")
    ws = ledger.ws
    start = tree if tree is not None else ws.base
    prior = digest(start)
    count = 0
    skipped = 0
    ledger.start_run(run, agent or Path(argv[0]).name, usd)
    result = {"status": "interrupted", "exit": None}
    try:
        with ws.checkout(start) as root:
            _agent_git(root)

            def observe():
                nonlocal prior, count, skipped
                try:
                    current = read_tree(root, ws.base)
                except (OSError, ValueError):
                    skipped += 1
                    return
                if prior == digest(current):
                    return
                if count >= limit:
                    skipped += 1
                    return
                count += 1
                prior = ledger.record(run, f"sample-{count}", current)

            prompt = {
                "goal": ws.spec["goal"],
                "paths": ws.spec["paths"],
                "checks": ws.names,
                "requires": ws.spec.get("requires", {}),
                "resume": task,
            }
            env = {k: os.environ[k] for k in inherit if k in os.environ}
            env.update(
                MOSAIC_STATE=str(ledger.state),
                MOSAIC_RUN=run,
                MOSAIC_ROOT=str(root),
                MOSAIC_TASK=json.dumps(prompt, ensure_ascii=False),
            )
            args = [env["MOSAIC_TASK"] if a == "{task}" else a for a in argv]
            try:
                result = execute(
                    root, args, timeout, env=env, observe=observe, interval=interval, meter=meter
                )
                # Command transcripts can contain secrets. Store digests only.
                for key in ("stderr", "stdout"):
                    result[key + "_tail_digest"] = digest(result.pop(key))
            finally:
                result.update(samples=count, skipped=skipped)
                result["terminal"] = ledger.record(run, "terminal", read_tree(root, ws.base))
    finally:
        ledger.finish_run(run, result)
    return result


def discover(repo, base, paths, goal, start, pattern, timeout):
    """Run discovery against the exact base and freeze its observed test IDs."""
    from .workspace import Workspace, path_ok

    if (start != "." and not path_ok(start)) or "/" in pattern or not pattern:
        raise ValueError("expected a relative test directory and file pattern")
    argv = ["{python}", "-I", "-B", "{unittest}", start, pattern]
    spec = {
        "version": 1,
        "goal": goal,
        "timeout": timeout,
        "paths": paths,
        "probe": {"argv": argv, "names": ["pending"]},
    }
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
