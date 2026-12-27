"""SQLite check for the direct Git replay of Django 16560."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def main():
    mode, config, tests, driver, dependencies, *extra = sys.argv[1:]
    request = json.loads(Path(config).read_bytes())
    subprocess.run(
        ["git", "apply", "--no-index", "--whitespace=nowarn", tests], timeout=120, check=True
    )
    observation = {"case": "16560", "dependencies": dependencies, "names": request["labels"]}
    profile = json.loads(os.environ.get("MOSAIC_COVERAGE", "null"))
    if profile:
        observation["coverage"] = profile["paths"]
    trial = subprocess.run(
        [sys.executable, "-IB", driver],
        input=json.dumps(observation).encode(),
        capture_output=True,
        timeout=600,
        check=False,
    )
    if trial.returncode:
        raise ValueError(trial.stderr[-800:])
    results = json.loads(trial.stdout)
    if results["skipped"] or sorted(results["passed"]) != request["ids"]:
        raise ValueError("different upstream tests")
    checks = results["passed"]
    if mode == "gate":
        (script,) = extra
        comparison = subprocess.run(
            [sys.executable, "-IB", script, "16560", str(Path.cwd()), dependencies],
            timeout=600,
            check=True,
            capture_output=True,
        )
        observations = json.loads(comparison.stdout)
        if len(observations) != request["count"]:
            raise ValueError("different comparison grid")
        checks["additional"] = (
            hashlib.sha256(canonical(observations)).hexdigest() == request["digest"]
        )
    if profile:
        if request["ids"] != profile["names"]:
            raise ValueError("different bit positions")
        print(json.dumps({"checks": checks, "hits": results["profile"]}))
    else:
        print(json.dumps(checks))


if __name__ == "__main__":
    main()
