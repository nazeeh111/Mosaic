"""Turn a failed slice into an experiment, then use its result to infer a bound."""

import argparse
import json
import shutil
import sys
import tempfile
from pathlib import Path

from quickstart import ROOT, call

BASE = """def sample(values, limit):
    return []
"""
ATTEMPT = """def sample(values, limit):
    result = values[:limit]
    return result
"""
TESTS = """import unittest
from preview import sample

class Preview(unittest.TestCase):
    def test_negative(self):
        self.assertEqual(sample([1,2,3,4], -2), [1])
    def test_zero(self):
        self.assertEqual(sample([1,2,3,4], 0), [1])
    def test_room(self):
        self.assertEqual(sample([1,2,3,4], 2), [1,2])
"""
EXTRA = """from preview import sample
for width in range(33):
    values = list(range(width))
    for n in range(-40,41):
        expected = [x for x in values if x == 0 or x < n]
        if sample(values[:], n) != expected:
            raise ValueError((width, n))
"""


def run(command, root):
    repo = root / "repo"
    (repo / "tests").mkdir(parents=True)

    def git(*args):
        return call(
            [
                "git",
                "-c",
                "user.name=Local",
                "-c",
                "user.email=demo@localhost",
                "-c",
                "commit.gpgSign=false",
                *args,
            ],
            repo,
        )

    def mosaic(*args):
        return json.loads(call([*command, "--state", str(root / "state"), *map(str, args)], ROOT))

    source = repo / "preview.py"
    source.write_text(BASE)
    (repo / "tests/test_preview.py").write_text(TESTS)
    git("init", "-q")
    git("add", ".")
    git("commit", "-qm", "Preview at least one item when possible")
    source.write_text(ATTEMPT)
    patch = root / "try.patch"
    patch.write_text(git("diff", "--", "preview.py"))
    source.write_text(BASE)

    result = mosaic("rescue", patch, "--compose", "--budget", "8", "--repo", repo, "--json")
    report = json.loads(Path(result["report"]).read_bytes())
    trace = report["trace"]
    if len(report["snapshots"]) != 1 or not mosaic("audit", result["report"])["decision_replay"]:
        raise ValueError("expected one submitted patch and a reproducible search")
    for record in trace:
        passed = [name.rsplit(".", 1)[-1] for name, ok in record["checks"].items() if ok]
        print(f"{record['role']:7}  {', '.join(passed) or 'no checks passed'}")
    if not (
        trace[-1]["decision"]["trial"] == trace[2]["mask"]
        and trace[-1]["decision"]["gained"]
        and trace[2]["passed"] != 7
    ):
        raise ValueError("the final choice needs the failed trial")

    gate = root / "acceptance.json"
    gate.write_text(
        json.dumps(
            {
                "version": 1,
                "goal": "Preview nonempty input even on a small request",
                "paths": ["preview.py"],
                "checks": {"grid": ["{python}", "-B", "-c", EXTRA]},
            },
            indent=2,
        )
    )
    proof = mosaic("certify", result["report"], "--gate", gate)
    if (
        not proof["new_over_failed_pool"]
        or len(proof["inputs"]) != 1
        or git("status", "--porcelain")
    ):
        raise ValueError("unverified solution or changed checkout")
    (root / "certification.json").write_text(json.dumps(proof, indent=2) + "\n")
    git("apply", "--check", result["patch"])
    git("apply", result["patch"])
    print("\n" + source.read_text())
    print("One submission. The gate checked the patch on 2,673 cases twice.")
    print("Recovery model calls  ", report["cost"]["recovery_model_calls"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--installed", action="store_true")
    p.add_argument("--keep", type=Path)
    args = p.parse_args()
    cmd = [sys.executable, "-B", "-m", "mosaic"]
    if args.installed:
        exe = shutil.which("mosaic")
        if not exe:
            p.error("install Mosaic first")
        cmd = [exe]
    if args.keep:
        args.keep.mkdir(parents=True)
        run(cmd, args.keep.resolve())
    else:
        with tempfile.TemporaryDirectory(prefix="mosaic-one-") as tmp:
            run(cmd, Path(tmp))
