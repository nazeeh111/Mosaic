"""Exercise an interrupted worker and an MCP handoff using the official TypeScript SDK."""

import argparse
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

from quickstart import ROOT, call

RULES = "def pair(first, second):\r\n    return first.lower() + ':' + second.lower()\r\n"
PROBE = """import json
from flags import ENABLED
from rules import pair
s = pair('hi', 'ä')
print(json.dumps(dict(head=s.startswith('HI'), tail=s.endswith('Ä'),
                      separator=':' in s, enabled=ENABLED)))
"""
GRID = """from flags import ENABLED
from rules import pair
assert ENABLED
for x in ['', 'a', 'z', '¡', 'ß', 'Σ', 'ä', '3', ':', '字']:
    for y in ['', 'a', '3', 'ß', 'é', 'β', 'Γ', '!', '?']:
        assert pair(x, y) == ':'.join(map(str.upper, (x, y)))
"""


def run(root, sdk):
    repo = root / "sample"
    repo.mkdir()
    (repo / "rules.py").write_bytes(RULES.encode())
    (repo / "flags.py").write_text("ENABLED = False\n")
    (repo / "private-check.py").write_text(PROBE, encoding="utf-8")
    git = ["git", "-c", "core.hooksPath=" + os.devnull, "-c", "core.autocrlf=false"]
    author = ["-c", "user.name=Local", "-c", "user.email=demo@localhost"]
    call([*git, "init", "-q", "-b", "main"], repo)
    call([*git, "add", "."], repo)
    call([*git, *author, "commit", "--no-gpg-sign", "-qm", "Lowercase pairs"], repo)

    def mosaic(*args, expected=0):
        cmd = [sys.executable, "-B", "-m", "mosaic", "--state", root / ".mosaic", *args]
        return json.loads(call(cmd, ROOT, expected))

    shared = {
        "version": 1,
        "goal": "Uppercase both fields and enable the rule.",
        "paths": ["rules.py", "flags.py"],
        "requires": {"rules.py": ["flags.py"]},
    }

    def contract(name, **options):
        task = root / (name + ".json")
        task.write_text(json.dumps({**shared, **options}))
        return task

    probe = {
        "names": ["head", "tail", "separator", "enabled"],
        "argv": ["{python}", "-B", "private-check.py"],
    }
    mosaic("init", contract("task", probe=probe, support=["private-check.py"]), "--repo", repo)
    # Both files are reverted. Only explicit checkpoints can arrive before this poll.
    launch = ["run", "--timeout", "150", "--interval", "240", "--usd", "0"]
    client = ["node", ROOT / "examples/sdk-worker.mjs", sdk, sys.executable]
    resume = []
    for stage, code in (("first", 17), ("second", 19)):
        out = mosaic(*launch, *resume, stage, "--", *client, stage, expected=1)
        assert (out["exit"], out["events"], out["skipped"], out["samples"]) == (code, 1, 0, 0), out
        assert out["terminal"] == out["start_tree"] and not out["git_history"]["captured"]
        assert out["independent"] == (stage == "first")
        result = mosaic("recover", "--budget", "4", expected=int(stage == "first"))
        folder = Path(result["directory"])
        report = folder / "report.json"
        assert mosaic("audit", report)["decision_replay"]
        assert not result["cost"]["recovery_model_calls"]
        if stage == "first":
            assert result["residual"]["missing"] == ["tail"]
            print("The first client disconnected. Only the second field still fails.")
            resume = ["--from-next", folder / "next.json"]
    assert result["status"] == "selected"
    gate = contract("gate", checks={"grid": ["{python}", "-B", "-c", GRID]})
    proof = mosaic("certify", report, "--gate", gate)
    assert (
        proof["passed"] and not proof["new_over_failed_pool"] and len(proof["confirmations"]) == 2
    )
    (root / "certificate.json").write_text(json.dumps(proof, indent=2) + "\n")
    call([*git, "apply", "--check", folder / "solution.patch"], repo)
    assert not call([*git, "status", "--porcelain"], repo)
    print("Mosaic selected the second checkpoint. It passed 90 Unicode input pairs twice.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--sdk",
        type=Path,
        default=ROOT / "work/sdk-client",
        help="directory containing the installed SDK's node_modules",
    )
    parser.add_argument("--keep", type=Path, help="store receipts in a new directory")
    args = parser.parse_args()
    if (
        not shutil.which("node")
        or not (args.sdk / "node_modules/@modelcontextprotocol/sdk").is_dir()
    ):
        parser.error("Install Node.js and the local SDK as described in docs/sdk-example.md")
    if args.keep:
        args.keep.mkdir(parents=True, exist_ok=False)
        run(args.keep.resolve(), args.sdk.resolve())
    else:
        with tempfile.TemporaryDirectory(prefix="mosaic-sdk-") as directory:
            run(Path(directory).resolve(), args.sdk.resolve())
