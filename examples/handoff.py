"""One failing check, two partial patches and a worker that discards its new edit."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = """def split(line):
    return line.split('|')


def trim(items):
    return [s.rstrip() for s in items]


def fold(items):
    return [s.upper() for s in items]


def unique(items):
    return list(items)
"""
SUITE = """import unittest
from tags import split, trim, fold, unique

class Tags(unittest.TestCase):
    def test_import(self):
        words = split(" Blue, RED,blue ")
        self.assertEqual(words, [" Blue", " RED", "blue "])
        words = trim(words)
        self.assertEqual(words, ["Blue", "RED", "blue"])
        words = fold(words)
        self.assertEqual(words, ["blue", "red", "blue"])
        self.assertEqual(unique(words), ["blue", "red"])
"""
GATE = """import itertools
from tags import split, trim, fold, unique
for n in range(1,5):
    for words in itertools.product([' Red', 'red ', 'blue', 'Blue ', ' GREEN '], repeat=n):
        expected = []
        for word in words:
            item = word.strip().lower()
            if item not in expected:
                expected.append(item)
        assert unique(fold(trim(split(','.join(words))))) == expected
"""


def worker(task):
    """A deterministic stand-in. Contribute only the previously missing operation."""
    from mosaic.feedback import probe

    path = Path("tags.py")
    before = path.read_text()
    gap = task["resume"]
    assert gap["progress"]["check"] == gap["missing"][0]
    assert gap["progress"]["witness_edits_reached"] == 4
    assert "return list(items)" in before
    # This worker fixes deduplication but reintroduces the old delimiter.
    broken = before.replace("list(items)", "list(dict.fromkeys(items))").replace(
        "split(',')", "split('|')"
    )
    path.write_text(broken)
    reply = probe("before undo", {gap["missing"][0]: False})
    path.write_text(before)
    assert reply["current"]["missing"] == gap["missing"]
    raise SystemExit(13)


def run(folder, installed):
    folder = folder.resolve()
    repo = folder / "tags"
    repo.mkdir()

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=repo, timeout=120)

    (repo / "tests").mkdir()
    (repo / "tests/test_tags.py").write_text(SUITE)
    path = repo / "tags.py"
    path.write_text(SOURCE)
    git("init", "-q")
    git("add", ".")
    git(
        "-c",
        "user.name=Demo",
        "-c",
        "user.email=demo@localhost",
        "-c",
        "commit.gpgSign=false",
        "commit",
        "-qm",
        "Incomplete tag import",
    )
    attempts = [
        SOURCE.replace("split('|')", "split(',')").replace("s.upper()", "s.lower()"),
        SOURCE.replace("s.rstrip()", "s.strip()").replace("list(items)", "tuple(items)"),
    ]
    files = []
    for i, attempt in enumerate(attempts):
        path.write_text(attempt)
        patch = folder / f"attempt-{i}.patch"
        patch.write_bytes(git("diff", "--", "tags.py"))
        files.append(str(patch))
    path.write_text(SOURCE)
    plan = folder / "team.json"
    plan.write_text(
        json.dumps(
            {
                "reserve_usd": 0,
                "search_budget": 4,
                "coverage": True,
                "agents": [
                    {
                        "name": "last-step",
                        "argv": [
                            sys.executable,
                            "-B",
                            str(Path(__file__).resolve()),
                            *(["--installed"] if installed else []),
                            "--worker",
                            "{task}",
                        ],
                        "limit": 1,
                        "timeout": 600,
                        "interval": 900,
                        "feedback": 1,
                        "reserve_usd": 0,
                        "usd": 0,
                    }
                ],
            }
        )
    )
    cmd = ["mosaic"] if installed else [sys.executable, "-B", "-m", "mosaic"]
    args = [
        *cmd,
        "--state",
        str(folder / "state"),
        "rescue",
        "--repo",
        str(repo),
        "--timeout",
        "180",
        "--json",
        "--plan",
        str(plan),
        *files,
    ]

    def execute():
        proc = subprocess.run(
            args, cwd=ROOT, capture_output=True, text=True, timeout=3600, check=False
        )
        if proc.returncode not in (0, 1):
            raise RuntimeError(proc.stderr)
        return json.loads(proc.stdout)

    result = execute()
    (folder / "receipt.json").write_text(json.dumps(result, indent=2))
    team = result["team"]
    cost = team["invocation"]
    assert cost["feedback_attempts"] == 1
    assert cost["attempts"] == sum(s["search"]["attempts"] for s in team["history"]) + 1
    assert result["test_processes"] == 1 + sum(v["test_processes"] for v in cost["stages"].values())
    first = team["history"][0]
    task = json.loads((Path(first["result"]) / "next.json").read_bytes())
    progress = task["progress"]
    print(
        "The test still failed. Visited edit regions grew from",
        progress["base_edits_reached"],
        "to",
        progress["witness_edits_reached"],
        flush=True,
    )
    assert first["exit"] == 13 and team["calls"] == {"last-step": 1}
    print(
        "Worker reverted the new operation. Test processes including discovery",
        result["test_processes"],
        flush=True,
    )
    report = json.loads(Path(result["report"]).read_bytes())
    assert (
        result["audited"] and result["status"] == "recovered" and result["new_over_failed_pool"]
    ), result["status"]
    assert report["tree"] not in {s["tree"] for s in report["snapshots"]}
    # The worker received three earlier edits and therefore saw all of the
    # needed changes across its versions. Only the wrapper came from it.
    assert not report["cross_run_required"]
    attribution = result["after_handoff"]
    assert len(attribution["inherited"][first["run"]]) == 3
    assert attribution["cover"]["minimum_cardinality"] and len(attribution["cover"]["by_run"]) == 3
    assert len(attribution["cover"]["by_run"][first["run"]]) == 2
    print("After subtracting the worker's starting edits, all three inputs contributed.")
    assert all(r["passed"] == 0 for r in report["trace"] if r["role"] in ("input", "base"))
    assert not git("status", "--porcelain")
    again = execute()
    assert again["team"]["invocation"]["launches"] == 0
    assert Path(again["patch"]).read_bytes() == Path(result["patch"]).read_bytes()
    git("apply", "--check", result["patch"])
    git("apply", result["patch"])
    for _ in range(2):
        subprocess.run([sys.executable, "-B", "-c", GATE], cwd=repo, check=True, timeout=180)
    print("Combined patch passed 780 additional tag lists twice. Rerun launched no worker.")
    print(git("diff", "--", "tags.py").decode())


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--installed", action="store_true")
    p.add_argument("--keep", type=Path)
    p.add_argument("--worker", help=argparse.SUPPRESS)
    args = p.parse_args()
    if args.worker:
        if not args.installed:
            sys.path.insert(0, str(ROOT))
        worker(json.loads(args.worker))
    if args.keep:
        args.keep.mkdir(parents=True)
        run(args.keep, args.installed)
    else:
        with tempfile.TemporaryDirectory() as folder:
            run(Path(folder), args.installed)
