"""Scripted worker for quickstart.py --codex-mcp. No prompts, login or model turn."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from quickstart import SOURCE


def exercise(proc, root, index, attempt):
    def rpc(method, params, seq):
        request = {"jsonrpc": "2.0", "method": method, "params": params}
        if seq:
            request["id"] = seq
        print(json.dumps(request), file=proc.stdin, flush=True)
        if seq:
            for line in proc.stdout:
                response = json.loads(line)
                if response.get("id") == seq and "method" not in response:
                    if "error" in response:
                        raise RuntimeError(response["error"])
                    return response["result"]
            raise RuntimeError("Codex app server closed the stream")

    rpc(
        "initialize",
        {
            "clientInfo": {"name": "mosaic_demo", "version": "1"},
            "capabilities": {"experimentalApi": True},
        },
        1,
    )
    rpc("initialized", {}, None)
    thread = rpc(
        "thread/start",
        {
            "ephemeral": True,
            "cwd": str(root),
            "approvalPolicy": "never",
            "sandbox": "read-only",
        },
        2,
    )["thread"]["id"]

    def tool(name, arguments, seq):
        result = rpc(
            "mcpServer/tool/call",
            {
                "threadId": thread,
                "server": "mosaic",
                "tool": name,
                "arguments": arguments,
            },
            seq,
        )
        if result["isError"]:
            raise RuntimeError(f"{name} rejected the call")
        return json.loads(result["content"][0]["text"])

    task = tool("mosaic_task", {}, 3)
    path = root / "pages.py"
    if task["paths"] != ["pages.py"] or path.read_text() != SOURCE:
        raise ValueError("expected the quickstart fixture")
    label = "before-revert-" + index
    try:
        path.write_text(attempt)
        if "feedback" in task:
            receipt = tool(
                "mosaic_probe", {"label": label, "expect": dict.fromkeys(task["checks"], True)}, 4
            )
            assert receipt["prediction"]["contradicted"]
            assert receipt["current"]["gained"] and receipt["current"]["lost"]
            assert receipt["best"]["confirmed"] == 2
            subprocess.run(["git", "apply", "--check", receipt["patch"]["path"]], check=True)
        else:
            receipt = tool("mosaic_checkpoint", {"label": label}, 4)
            if not receipt["queued"] or receipt["label"] != label:
                raise RuntimeError("no edit queued")
    finally:
        path.write_text(SOURCE)


def worker(index, attempt):
    root = Path(os.environ["MOSAIC_ROOT"])
    if not root.samefile(Path.cwd()):
        raise ValueError("expected a Mosaic worker")
    with tempfile.TemporaryDirectory(prefix="mosaic-codex-") as tmp:
        home = Path(tmp) / ".codex"
        home.mkdir()
        (home / "config.toml").write_text(f"""
model_provider = "disabled"
check_for_update_on_startup = false

[model_providers.disabled]
name = "No model"
base_url = "http://127.0.0.1:0/v1"
wire_api = "responses"
supports_websockets = false

[analytics]
enabled = false

[mcp_servers.mosaic]
command = {json.dumps(shutil.which("mosaic"))}
args = ["worker-mcp"]
env_vars = ["MOSAIC_ROOT", "MOSAIC_TASK"]
startup_timeout_sec = 60
tool_timeout_sec = 120
""")
        env = {key: os.environ[key] for key in ("PATH", "MOSAIC_ROOT", "MOSAIC_TASK")}
        env.update(HOME=tmp, CODEX_HOME=str(home))
        with subprocess.Popen(
            ["codex", "app-server", "--stdio"],
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
            encoding="utf-8",
        ) as proc:
            try:
                exercise(proc, root, index, attempt)
            finally:
                proc.stdin.close()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()


if __name__ == "__main__":
    worker(*sys.argv[1:])
    raise SystemExit(7 if "feedback" in json.loads(os.environ["MOSAIC_TASK"]) else 1)
