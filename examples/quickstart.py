"""Run the public CLI offline in a new temporary Git repository."""

from __future__ import annotations

import argparse
import json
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


def run(command, root):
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
    (repo / "tests/test_pages.py").write_text(SUITE)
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
        out = mosaic(
            "run", "--usd", "0", f"worker-{i}", "--", sys.executable, "-c", code, expected=1
        )
        assert out["exit"] == 1
        if i == 0:
            gap = mosaic("recover", "--budget", "6", expected=1)
            print("First gap", gap["residual"]["missing"])
    result = mosaic("recover", "--budget", "12", "--reuse")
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
    parser.add_argument("--keep", type=Path, help="create this directory and keep the demo")
    options = parser.parse_args()
    command = ["mosaic"] if options.installed else [sys.executable, "-m", "mosaic"]
    if options.keep:
        options.keep.mkdir(parents=True, exist_ok=False)
        print("Results", run(command, options.keep.resolve()))
    else:
        with tempfile.TemporaryDirectory(prefix="mosaic-demo-") as tmp:
            run(command, Path(tmp).resolve())
