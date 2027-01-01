"""Local tools for a worker. Only the supervisor can measure a proposed experiment."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from . import __version__
from .execution import _unique, checkpoint

SERVER = {"name": "mosaic-worker", "version": __version__}
MODERN = "2026-07-28"
LEGACY = ("2025-11-25", "2025-06-18")
META = "io.modelcontextprotocol/"
LIMIT = 128 * 1024
TOOLS = [
    {
        "name": "mosaic_task",
        "description": "Read the goal, editable paths, check names and any remaining behaviors in this worker.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
    },
    {
        "name": "mosaic_checkpoint",
        "description": "Queue the current editable files before changing or reverting them. This does not run tests or commit changes.",
        "inputSchema": {
            "type": "object",
            "properties": {"label": {"type": "string", "minLength": 1, "maxLength": 200}},
            "required": ["label"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False},
    },
]


PROBE = {
    "name": "mosaic_probe",
    "description": "Checkpoint current files, have the supervisor test them, and try counterfactual repairs. Returns measured gains, losses and a local patch path when a strict improvement is found. No source is applied.",
    "inputSchema": {
        "type": "object",
        "properties": {
            "label": {"type": "string", "minLength": 1, "maxLength": 200},
            "expect": {"type": "object", "additionalProperties": {"type": "boolean"}},
        },
        "required": ["label"],
        "additionalProperties": False,
    },
    "annotations": {"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False},
}


def _invalid_constant(value):
    raise ValueError("expected a JSON number")


def _decode(text):
    return json.loads(text, object_pairs_hook=_unique, parse_constant=_invalid_constant)


def _context():
    if not os.environ.get("MOSAIC_ROOT") or not os.environ.get("MOSAIC_TASK"):
        raise ValueError("worker-mcp must run inside a Mosaic worker")
    task = _decode(os.environ["MOSAIC_TASK"])
    view = {key: task[key] for key in ("goal", "paths", "checks", "requires")}
    if "feedback" in task:
        view["feedback"] = task["feedback"]
    if "isolate" in task:
        view["isolate"] = task["isolate"]
    if resume := task.get("resume"):
        view["resume"] = {
            key: resume[key]
            for key in (
                "missing",
                "preserve",
                "incompatible",
                "core_minimum_cardinality",
                "scope",
                "scope_certificate",
                "progress",
                "source_errors",
            )
            if key in resume
        }
        if "demonstrations" in resume:
            view["resume"]["demonstrations"] = {
                k: resume["demonstrations"][k] for k in ("manifest", "sha256", "count", "bytes")
            }
    return view


def _content(value, failed=False):
    return {
        "content": [{"type": "text", "text": json.dumps(value, allow_nan=False)}],
        "isError": failed,
    }


def _probe_content(receipt):
    # Leave space for JSON escaping and the protocol envelope. Do not let
    # thousands of check names exhaust the worker's context window.
    output = _content(receipt, not receipt.get("report"))
    if len(json.dumps(output)) < LIMIT // 2:
        return output
    summary = {
        k: v
        for k, v in receipt.items()
        if k not in ("contrasts", "conflict", "prediction", "current", "best", "new_regions")
    }
    summary["abridged"] = True
    for key in ("current", "best", "prediction"):
        if key in receipt:
            summary[key] = {
                (name + "_count" if isinstance(v, (dict, list)) else name): len(v)
                if isinstance(v, (dict, list))
                else v
                for name, v in receipt[key].items()
            }
    return _content(summary, not summary.get("report"))


class Worker:
    def __init__(self):
        self.task = _context()
        self.tools = [*TOOLS, PROBE] if "feedback" in self.task else TOOLS
        self.root = Path(os.environ["MOSAIC_ROOT"])
        self.events = self.root / ".mosaic/events"
        if (
            not self.root.is_absolute()
            or self.root.is_symlink()
            or self.events.parent.is_symlink()
            or self.events.is_symlink()
            or not self.events.is_dir()
        ):
            raise ValueError("invalid worker event directory")
        self.start = self.events.stat()
        self.legacy = False
        self.count = 0

    def call(self, name, args):
        if name == "mosaic_task":
            return _content(self.task) if not args else _content("No arguments expected.", True)
        label = args.get("label")
        if (
            set(args) - ({"label", "expect"} if name == "mosaic_probe" else {"label"})
            or not isinstance(label, str)
            or not label.strip()
            or len(label) > 200
            or not label.isprintable()
        ):
            return _content("Use a short, printable label.", True)
        try:
            if (
                self.count >= 128
                or self.root.is_symlink()
                or not os.path.samestat(self.start, self.events.stat())
            ):
                raise ValueError("worker changed")
            if name == "mosaic_probe" and "feedback" in self.task:
                from .feedback import probe

                if "expect" in args and not isinstance(args["expect"], dict):
                    return _content("Expected a map of check names to booleans.", True)
                receipt = probe(label, args.get("expect"))
                self.count += 1
                return _probe_content(receipt)
            event = checkpoint(label)
        except (OSError, ValueError, KeyError, TypeError):
            return _content(
                "No checkpoint queued. Check the worker, its editable paths and the event limit.",
                True,
            )
        self.count += 1
        return _content({"queued": True, **event})

    def request(self, msg):
        reply = {"jsonrpc": "2.0", "id": None}

        def error(code, message, **extra):
            return {**reply, "error": {"code": code, "message": message, **extra}}

        if (
            not isinstance(msg, dict)
            or msg.get("jsonrpc") != "2.0"
            or not isinstance(msg.get("method"), str)
        ):
            return error(-32600, "Invalid request")
        if "id" not in msg:
            # Notifications must never capture an edit.
            return None
        if type(msg["id"]) not in (str, int):
            return error(-32600, "Invalid request")
        reply["id"] = msg["id"]
        method = msg["method"]
        params = msg.get("params", {})
        if not isinstance(params, dict) or not isinstance(params.get("_meta", {}), dict):
            return error(-32602, "Invalid params")
        meta = params.get("_meta", {})
        version = meta.get(META + "protocolVersion")
        modern = version is not None
        if modern:
            if not isinstance(version, str) or not isinstance(
                meta.get(META + "clientCapabilities"), dict
            ):
                return error(-32602, "Invalid request metadata")
            if version != MODERN:
                return error(
                    -32022,
                    "Unsupported protocol version",
                    data={"supported": [MODERN, *LEGACY], "requested": version},
                )
        if method == "initialize" and not modern:
            requested = params.get("protocolVersion")
            if (
                self.legacy
                or not isinstance(requested, str)
                or not isinstance(params.get("capabilities"), dict)
                or not isinstance(params.get("clientInfo"), dict)
            ):
                return error(-32602, "Invalid initialization")
            self.legacy = True
            result = {
                "protocolVersion": requested if requested in LEGACY else LEGACY[0],
                "serverInfo": SERVER,
                "capabilities": {"tools": {}},
            }
        elif method == "ping":
            result = {}
        elif not (self.legacy or modern):
            return error(-32602, "Initialize first or supply protocol metadata")
        elif method == "server/discover" and modern:
            result = {"supportedVersions": [MODERN, *LEGACY], "capabilities": {"tools": {}}}
        elif method == "tools/list":
            result = {"tools": self.tools}
        elif method == "tools/call":
            name = params.get("name")
            args = params.get("arguments", {})
            if name not in [t["name"] for t in self.tools] or not isinstance(args, dict):
                return error(-32602, "Unknown tool or invalid arguments")
            result = self.call(name, args)
        else:
            return error(-32601, "Method not found")
        if modern:
            result.update(resultType="complete", _meta={META + "serverInfo": SERVER})
            if method in ("server/discover", "tools/list"):
                # Only the static tool definitions are public. Never cache worker data.
                result.update(ttlMs=0, cacheScope="public")
        return {**reply, "result": result}


def serve():
    worker = Worker()
    stream = sys.stdin.buffer
    while raw := stream.readline(LIMIT + 1):
        if len(raw) > LIMIT:
            raise ValueError("oversized MCP line")
        try:
            request = _decode(raw.decode("utf-8"))
        except (ValueError, RecursionError):
            result = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": "Parse error"},
            }
        else:
            result = worker.request(request)
        if result is not None:
            print(json.dumps(result, allow_nan=False), flush=True)
