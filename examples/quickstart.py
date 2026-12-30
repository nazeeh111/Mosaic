"""Run the public CLI offline in a new temporary Git repository."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = """def page(items, offset, count):
    start = offset
    end = start + count
    return list(items[start:end])
"""
SUITE = """import unittest
from pages import page

class Pagination(unittest.TestCase):
    def test_negative_offset(self):
        self.assertEqual(page("abcdef", -2, 2), ["a", "b"])

    def test_negative_count(self):
        self.assertEqual(page("abcdef", 1, -2), [])

    def test_list_output(self):
        self.assertIs(type(page([1, 2], 0, 1)), list)
        self.assertEqual(page("abc", 1, 1), ["b"])
"""
GATE = """from pages import page
for start in range(-8, 8):
    for count in range(-7, 7):
        good = [i for i in range(10) if max(start,0) <= i < max(start,0)+max(0,count)]
        assert page(range(10),start,count) == good
"""


def call(cmd, cwd, expected=0):
    done = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=180, check=False)
    if done.returncode != expected:
        raise RuntimeError(
            f"exit {done.returncode}, expected {expected}\n{done.stdout}\n{done.stderr}"
        )
    return done.stdout


def run(command, root, *, codex_mcp=False, live=False):
    repo = root / "sample"
    repo.mkdir()

    def git(*args):
        return call(
            [
                "git",
                "-c",
                "user.name=Offline",
                "-c",
                "user.email=demo@localhost",
                "-c",
                "commit.gpgSign=false",
                *args,
            ],
            repo,
        )

    def mosaic(*args, expected=0):
        return json.loads(
            call([*command, "--state", str(root / ".mosaic"), *map(str, args)], ROOT, expected)
        )

    (repo / "tests").mkdir()
    # In the live example the two value checks let a worker separately
    # observe a successful fix and a regression in the container type.
    suite = SUITE
    if live:
        suite = suite.replace('page("abcdef", -2, 2)', 'list(page("abcdef", -2, 2))')
        suite = suite.replace('page("abcdef", 1, -2)', 'list(page("abcdef", 1, -2))')
    (repo / "tests/test_pages.py").write_text(suite)
    (repo / "pages.py").write_text(SOURCE)
    git("init", "-q", "-b", "main")
    git("add", ".")
    git("commit", "-qm", "Pagination with two edge cases")
    spec = mosaic(
        "discover",
        "--repo",
        repo,
        "--goal",
        "Clamp negative offsets and counts independently.",
        "--path",
        "pages.py",
    )
    task = root / "task.json"
    task.write_text(json.dumps(spec))
    mosaic("init", task, "--repo", repo)
    # Simulate two failed editing processes, each with a different partial
    # repair and the same regression. No external agent or model is required.
    for i, (old, new) in enumerate(
        [("start = offset", "start = max(0, offset)"), ("start + count", "start + max(0, count)")]
    ):
        attempt = SOURCE.replace(old, new).replace("list(items", "tuple(items")
        code = (
            f"from pathlib import Path;Path('pages.py').write_text({attempt!r});raise SystemExit(1)"
        )
        if live:
            code = f"""
import json,subprocess
from pathlib import Path
source=Path("pages.py")
source.write_text({attempt!r})
try:
    reply = json.loads(subprocess.check_output({command!r} + ["probe","before-revert-{i}"],cwd={str(ROOT)!r}))
    assert reply["current"]["lost"] and reply["current"]["gained"]
    assert reply["best"]["confirmed"] == 2
    subprocess.run(["git","apply","--check",reply["patch"]["path"]],check=True)
finally:
    source.write_text({SOURCE!r})
raise SystemExit(7)
"""
        if codex_mcp:
            helper = ROOT / "examples/codex_mcp.py"
            worker = [sys.executable, "-B", helper, str(i), attempt]
        else:
            worker = [sys.executable, "-c", code]
        out = mosaic(
            "run",
            *(["--feedback", "1"] if live else []),
            "--usd",
            "0",
            "--interval",
            "240",
            "--timeout",
            "150",
            f"worker-{i}",
            "--",
            *worker,
            expected=1,
        )
        assert out["exit"] == (7 if live else 1), out
        if codex_mcp or live:
            assert out["events"] == 1 and not out["skipped"] and not out["samples"], out
            assert out["start_tree"] == out["terminal"] and out["independent"] == (not live)
            assert out["git_history"]["captured"] == 0
            print(f"Worker {i} reverted its edit. The checkpoint survived.")
        if live:
            (receipt,) = out["feedback"]["receipts"]
            path = root / ".mosaic" / "results" / receipt["report"] / "report.json"
            assert mosaic("audit", path)["decision_replay"]
            active = json.loads(path.read_bytes())
            if i == 0:
                assert active["residual"]
                print("First gap", active["residual"]["missing"])
            else:
                assert active["status"] == "recovered" and active["cross_run_required"]
                print("Combined patch confirmed while the second worker was still running.")
        elif i == 0:
            gap = mosaic("recover", "--budget", "6", expected=1)
            print("First gap", gap["residual"]["missing"])
    result = mosaic("recover", "--budget", "0" if live else "12", "--reuse")
    if live:
        assert result["attempts"] == 0 and result["cost"]["retained_trials"] == 1
        print("Worker test processes", result["cost"]["worker_test_processes"])
    folder = Path(result["directory"])
    assert result["status"] == "recovered" and result["new_over_failed_pool"]
    gate = root / "gate.json"
    gate.write_text(
        json.dumps(
            {
                "version": 1,
                "goal": "Independent exhaustive grid",
                "paths": ["pages.py"],
                "checks": {"grid": ["{python}", "-c", GATE]},
            }
        )
    )
    receipt = mosaic("certify", folder / "report.json", "--gate", gate)
    assert receipt["new_over_failed_pool"] and len(receipt["confirmations"]) == 2
    report = json.loads((folder / "report.json").read_bytes())
    assert report["cross_run_required"] and receipt["contributors"]["minimum_cardinality"]
    assert set(receipt["contributors"]["by_run"]) == {"worker-0", "worker-1"}
    (root / "certificate.json").write_text(json.dumps(receipt, indent=2) + "\n")
    assert mosaic("verify", "--patch", folder / "solution.patch")["passed"]
    assert not git("status", "--porcelain")
    git("apply", "--check", str(folder / "solution.patch"))
    git("apply", str(folder / "solution.patch"))
    call([sys.executable, "-B", "-c", GATE], repo)
    print(git("diff", "--", "pages.py"))
    print("Both workers failed. The exported patch passed 224 input pairs twice.")
    print("Recovery model calls", result["cost"]["recovery_model_calls"])
    return folder


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--installed", action="store_true", help="exercise mosaic from PATH")
    parser.add_argument(
        "--codex-mcp",
        action="store_true",
        help="capture two reverted edits via installed Codex and Mosaic, without a model turn",
    )
    parser.add_argument(
        "--live",
        action="store_true",
        help="return measurements and a proposed patch to each running worker",
    )
    parser.add_argument("--keep", type=Path, help="create this directory and keep the demo")
    options = parser.parse_args()
    if options.codex_mcp and not all(shutil.which(cmd) for cmd in ("mosaic", "codex")):
        parser.error("--codex-mcp requires mosaic and codex on PATH")
    command = (
        ["mosaic"] if options.installed or options.codex_mcp else [sys.executable, "-m", "mosaic"]
    )
    if options.keep:
        options.keep.mkdir(parents=True, exist_ok=False)
        print(
            "Results",
            run(command, options.keep.resolve(), codex_mcp=options.codex_mcp, live=options.live),
        )
    else:
        with tempfile.TemporaryDirectory(prefix="mosaic-demo-") as tmp:
            run(command, Path(tmp).resolve(), codex_mcp=options.codex_mcp, live=options.live)
