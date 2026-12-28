"""Data-only importers. Never replay a command found in an agent trace."""

from __future__ import annotations

import json
import math
import re
import shlex
import time
from collections import Counter
from pathlib import Path

from .excerpts import project, selection
from .fragments import decode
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


def _diff_scope(raw, paths):
    """A plain diff and its exact file selection. Never interpret a shell program."""
    if not isinstance(raw, str) or any(c in raw.strip() for c in "\r\n"):
        return None
    try:
        args = shlex.split(raw)
    except ValueError:
        return None
    if args[:2] != ["git", "diff"]:
        return None
    args = args[2:]
    if args[:1] == ["HEAD"]:
        args = args[1:]
    if args[:1] == ["--"]:
        args = args[1:]
    if not args:
        return set(paths)
    scope = set(args)
    if any(a.startswith("-") for a in args) or not scope <= set(paths):
        return None
    return scope


def _mini(data, paths, *, fragments=None, excerpts=None):
    info = data["info"]
    messages = data["messages"]
    # In some sandboxes shell startup writes the same diagnostic before
    # every command. Match the complete first line, require corroboration
    # elsewhere in this episode, and leave all other leading text alone.
    warnings = Counter()
    for msg in messages:
        report = msg.get("extra") or {}
        raw = report.get("raw_output")
        if (
            msg.get("role") == "tool"
            and type(report.get("returncode")) is int
            and report["returncode"] == 0
            and isinstance(raw, str)
        ):
            header, newline, _ = raw[:1024].partition("\n")
            if newline and re.fullmatch(
                r"/[^:\r\n]*/\.(?:bashrc|bash_profile|profile): line \d+: [^\r\n]+: No such file or directory",
                header,
            ):
                warnings[header] += 1
    normalized = []

    def payload(text, label, lines=None):
        if isinstance(text, str) and warnings:
            header, sep, rest = text.partition("\n")
            if (
                sep
                and warnings[header] >= 2
                and (
                    rest.startswith("diff --git ")
                    if lines is None
                    else rest.endswith("\n") and rest.count("\n") == lines
                )
            ):
                normalized.append(label)
                return rest
        return text

    calls = {}
    ids = Counter(
        a.get("tool_call_id")
        for m in messages
        if m.get("role") == "assistant"
        for a in (m.get("extra") or {}).get("actions", [])
    )
    replies = Counter(m.get("tool_call_id") for m in messages if m.get("role") == "tool")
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
                if call and ids[call] == replies[call] == 1:
                    calls[call] = action.get("command")
            usage = (extra.get("response") or {}).get("usage") or {}
            if usage:
                usage_count += 1
            for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
                v = usage.get(key)
                if type(v) is int and v >= 0:
                    amounts[key] = amounts.get(key, 0) + v
        elif msg.get("role") == "tool":
            command = calls.pop(msg.get("tool_call_id"), None)
            if excerpts is not None and (window := selection(command, paths)):
                if type(extra.get("returncode")) is int and extra["returncode"] == 0:
                    label = f"lines-{i}"
                    text = payload(extra.get("raw_output"), label, window[2] - window[1] + 1)
                    excerpts.append((label, window, text))
                continue
            scope = _diff_scope(command, paths)
            if not scope or (len(scope) < len(paths) and fragments is None):
                continue
            if type(extra.get("returncode")) is int and extra["returncode"] == 0:
                label = f"diff-{i}"
                raw = payload(extra.get("raw_output"), label)
                if isinstance(raw, str) and (not raw or raw.startswith("diff --git ")):
                    if len(scope) == len(paths):
                        diffs.append((label, raw))
                    elif raw:
                        fragments.append((label, raw, scope))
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


def import_trace(ledger, run, path, *, instance=None, usd=None, fragments=False, excerpts=False):
    """Import a mini-SWE-agent trajectory or one unique SWE-bench prediction."""
    if not run.strip() or usd is not None and (usd < 0 or not math.isfinite(usd)):
        raise ValueError("expected a nonempty run ID and nonnegative cost")
    path = Path(path)
    if path.stat().st_size > 128_000_000:
        raise ValueError("input exceeds 128 MB")
    raw = path.read_bytes()
    pieces = []
    displays = []
    if instance:
        if fragments or excerpts:
            raise ValueError("fragments and excerpts require a mini-SWE-agent trajectory")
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
        patches, summary = _mini(
            json.loads(raw),
            ledger.ws.base,
            fragments=pieces if fragments else None,
            excerpts=displays if excerpts else None,
        )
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
    summary.update(input_digest=digest(raw), rejected=rejected, accepted=len(snapshots))
    if fragments:
        # A partial result can supply bytes, never an input verdict or a free proposal.
        # Bound the additional parsing and materialization, including repeated events.
        total = 0
        kept = 0
        for label, text, scope in pieces[:128]:
            patch = text.encode()
            try:
                part, meta = decode(ledger.ws, patch, scope=scope, archive=summary["input_digest"])
            except ValueError:
                rejected.append({"label": label, "digest": digest(patch)})
                continue
            total += sum(len((s or "").encode()) for s in part.values())
            if total > 128_000_000:
                raise ValueError("partial observations exceed 128 MB")
            snapshots.append((label, part, meta))
            kept += 1
        summary.update(fragments=kept, truncated_fragments=max(0, len(pieces) - 128))
    if excerpts:
        kept = 0
        volume = 0
        for label, (name, lo, hi), text in displays[:128]:
            meta = {"archive": summary["input_digest"], "paths": [name], "lines": [lo, hi]}
            part = {name: text}
            try:
                proposal = project(ledger.ws.base, part, meta)
            except ValueError:
                continue
            volume += len(proposal[name].encode())
            if volume > 128_000_000:
                raise ValueError("excerpt projections exceed 128 MB")
            snapshots.append((label, part, meta))
            kept += 1
        summary.update(excerpts=kept, skipped_excerpts=len(displays) - kept)
    if not snapshots:
        if fragments or excerpts:
            raise ValueError("no applicable complete or partial observations")
        raise ValueError("no applicable in-scope Git diff, verify base and editable files")
    if fragments or excerpts:
        snapshots.sort(key=lambda s: int(s[0].split("-")[1]) if s[0] != "terminal" else math.inf)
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
        for item in snapshots:
            ledger._insert(run, *item, at=now)
    return summary
