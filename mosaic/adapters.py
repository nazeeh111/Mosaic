"""Data-only importers. Never replay a command found in an agent trace."""

from __future__ import annotations

import json
import math
import re
import shlex
import time
from collections import Counter
from pathlib import Path

from .workspace import Workspace, canonical, digest, git, resolve


def codex_usage(stream):
    """Read counters only from completed turns. Ignore event bodies and model text."""
    totals = {}
    turns = 0
    stream.seek(0)
    for raw in stream:
        if len(raw) > 2_000_000 or b"turn.completed" not in raw:
            continue
        try:
            event = json.loads(raw)
        except (ValueError, UnicodeError):
            continue
        if not isinstance(event, dict) or event.get("type") != "turn.completed":
            continue
        data = event.get("usage")
        if not isinstance(data, dict):
            continue
        for k in (
            "input_tokens",
            "cached_input_tokens",
            "output_tokens",
            "reasoning_output_tokens",
        ):
            n = data.get(k)
            if type(n) is int and n >= 0:
                totals[k] = totals.get(k, 0) + n
        turns += 1
    return {"completed_turns": turns, "reported": totals}


def _diff_command(raw, paths):
    """Recognize only complete Git diff requests, never pipes or history."""
    if not isinstance(raw, str):
        return False
    try:
        args = shlex.split(raw)
    except ValueError:
        return False
    if args[:2] != ["git", "diff"]:
        return False
    args = args[2:]
    if args[:1] == ["HEAD"]:
        args = args[1:]
    if args[:1] == ["--"]:
        args = args[1:]
    return not args or set(args) == set(paths)


def _mini(data, paths):
    info = data["info"]
    messages = data["messages"]
    # In some sandboxes shell startup writes the same diagnostic before
    # every command. Match the complete first line, require corroboration
    # elsewhere in this episode, and leave all other leading text alone.
    warnings = Counter()
    for msg in messages:
        report = msg.get("extra") or {}
        raw = report.get("raw_output")
        if msg.get("role") == "tool" and report.get("returncode") == 0 and isinstance(raw, str):
            header, newline, _ = raw[:1024].partition("\n")
            if newline and re.fullmatch(
                r"/[^:\r\n]*/\.(?:bashrc|bash_profile|profile): line \d+: [^\r\n]+: No such file or directory",
                header,
            ):
                warnings[header] += 1
    normalized = []

    def payload(text, label):
        if isinstance(text, str) and warnings:
            header, sep, rest = text.partition("\n")
            if sep and warnings[header] >= 2 and rest.startswith("diff --git "):
                normalized.append(label)
                return rest
        return text

    calls = {}
    times = []
    diffs = []
    amounts = {}
    usage_count = 0
    for i, msg in enumerate(messages):
        extra = msg.get("extra") or {}
        stamp = extra.get("timestamp")
        if type(stamp) in (int, float) and math.isfinite(stamp):
            times.append(stamp)
        if msg.get("role") == "assistant":
            for action in extra.get("actions", []):
                call = action.get("tool_call_id")
                if call:
                    calls[call] = _diff_command(action.get("command"), paths)
            usage = (extra.get("response") or {}).get("usage") or {}
            if usage:
                usage_count += 1
            for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
                v = usage.get(key)
                if type(v) is int and v >= 0:
                    amounts[key] = amounts.get(key, 0) + v
        elif msg.get("role") == "tool" and calls.pop(msg.get("tool_call_id"), False):
            if extra.get("returncode") == 0:
                label = f"diff-{i}"
                raw = payload(extra.get("raw_output"), label)
                if isinstance(raw, str) and (not raw or raw.startswith("diff --git ")):
                    diffs.append((label, raw))
    if info.get("submission"):
        diffs.append(("terminal", payload(info["submission"], "terminal")))
    stats = info.get("model_stats") or {}
    summary = {
        "source": "mini-swe-agent",
        "api_calls": stats.get("api_calls"),
        "usage_records": usage_count,
        "reported": amounts,
        "observed_span": max(times) - min(times) if len(times) >= 2 else None,
        "provider_cost_field": stats.get("instance_cost"),
    }
    if normalized:
        summary["shell_diagnostic_removed"] = normalized
    return diffs, summary


def import_trace(ledger, run, path, *, instance=None, usd=None):
    """Import a mini-SWE-agent trajectory or one unique SWE-bench prediction."""
    if not run.strip() or usd is not None and (usd < 0 or not math.isfinite(usd)):
        raise ValueError("expected a nonempty run ID and nonnegative cost")
    path = Path(path)
    if path.stat().st_size > 128_000_000:
        raise ValueError("input exceeds 128 MB")
    raw = path.read_bytes()
    if instance:
        # Some published all_preds.jsonl archives hold a single JSON array.
        rows = (
            json.loads(raw)
            if raw.lstrip().startswith(b"[")
            else (json.loads(line) for line in raw.split(b"\n") if line.strip())
        )
        matches = []
        for row in rows:
            if not isinstance(row, dict) or not isinstance(row.get("instance_id"), str):
                raise TypeError("invalid prediction record")
            if row["instance_id"] == instance:
                matches.append(row)
        if len(matches) != 1 or not matches[0].get("model_patch"):
            raise ValueError("expected one nonempty prediction for the instance")
        patches = [("terminal", matches[0]["model_patch"])]
        summary = {"source": "SWE-bench", "instance": instance}
    else:
        patches, summary = _mini(json.loads(raw), ledger.ws.base)
    snapshots = []
    rejected = []
    for label, text in patches:
        if not isinstance(text, str):
            raise TypeError("expected a textual diff")
        try:
            tree = ledger.ws.apply(text.encode())
        except ValueError:
            rejected.append({"label": label, "digest": digest(text.encode())})
            continue
        snapshots.append((label, tree))
    if not snapshots:
        raise ValueError("no applicable in-scope Git diff, verify base and editable files")
    summary.update(input_digest=digest(raw), rejected=rejected, accepted=len(snapshots))
    return _store(ledger, run, usd, summary, snapshots)


def import_branch(ledger, run, ref, *, usd=None):
    """Record scoped text at each first-parent commit, including reversions."""
    if not run.strip() or usd is not None and (usd < 0 or not math.isfinite(usd)):
        raise ValueError("expected a nonempty run ID and nonnegative cost")
    ws = ledger.ws
    tip = resolve(ws.repo, ref)
    chain = git(ws.repo, "rev-list", "--first-parent", "--max-count=129", tip).decode().splitlines()
    if ws.revision not in chain:
        raise ValueError("task base must be on the first-parent chain within 128 commits")
    commits = list(reversed(chain[: chain.index(ws.revision)]))
    if not commits:
        raise ValueError("expected at least one commit newer than the task base")
    spec = {**ws.spec, "support": []}
    snapshots = []
    distinct = {}
    size = 0
    for commit in commits:
        # Only read the permitted paths. Keep dependencies and tests pinned
        # to the original task even if the agent committed its own checks.
        tree = Workspace(ws.repo, ws.state, commit, spec).base
        oid = digest(tree)
        if oid not in distinct:
            size += sum(len((text or "").encode()) for text in tree.values())
            if size > 128_000_000:
                raise ValueError("distinct branch inputs exceed 128 MB")
            distinct[oid] = tree
        snapshots.append(("terminal" if commit == tip else "git-" + commit, distinct[oid]))
    summary = {
        "source": "git",
        "base": ws.revision,
        "commits": commits,
        "terminal": digest(snapshots[-1][1]),
        "accepted": len(commits),
        "distinct": len(distinct),
    }
    return _store(ledger, run, usd, summary, snapshots)


def _store(ledger, run, usd, summary, snapshots):
    # Preserve all accepted events and the origin in one transaction.
    now = time.time()
    with ledger.db:
        if ledger.db.execute(
            "SELECT 1 FROM snapshots WHERE run=? UNION SELECT 1 FROM runs WHERE name=?", (run, run)
        ).fetchone():
            raise ValueError("run already recorded")
        ledger.db.execute(
            "INSERT INTO runs VALUES(?,?,?,?,?,?)",
            (run, now, now, canonical(summary), usd, summary["source"]),
        )
        for label, tree in snapshots:
            ledger.db.execute(
                "INSERT INTO snapshots(run,label,tree,at) VALUES(?,?,?,?)",
                (run, label, ledger._put(tree), now),
            )
    return summary
