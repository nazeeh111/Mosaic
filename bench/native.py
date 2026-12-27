"""Run native positive and negative controls before scoring an archived issue."""

from __future__ import annotations

import concurrent.futures
import json
import os
import resource
import subprocess
import sys
import tempfile
import time
import traceback
from contextlib import contextmanager
from pathlib import Path

from mosaic.workspace import digest, git

from .probes import NAMES
from .sources import CASES, DATA, EXPANSION, HISTORICAL, TRANSFER, manifest, prepare, unpack

HERE = Path(__file__).resolve().parent


def python(case):
    legacy = case in (
        "1142",
        "1921",
        "14531",
        "17139",
        "17655",
        "13798",
        "15875",
        "18211",
        "14248",
        "16597",
        "13091",
        "15809",
        "20438",
    )
    return os.environ.get(
        "MOSAIC_LEGACY_PYTHON" if legacy else "MOSAIC_BENCH_PYTHON", sys.executable
    )


def run(case, root, stage):
    script = HERE / ("probes.py" if stage == "probe" else "oracle.py")
    command = [python(case), "-I", "-B", str(script), case, str(root), str(DATA / "deps")]
    if stage == "oracle":
        # An older interpreter crashed on recursion in an archived input.
        # Keep the search runtime and all sealed decisions unchanged.
        if case == "20438":
            command[0] = os.environ.get("MOSAIC_BENCH_PYTHON", sys.executable)
        command.extend(CASES[case])
    start = time.perf_counter()
    cpu = resource.getrusage(resource.RUSAGE_CHILDREN)
    try:
        child = subprocess.run(
            command,
            cwd=root,
            capture_output=True,
            timeout=300,
            check=False,
            env={"LANG": "C", "PATH": os.defpath, "HOME": str(root), "TZ": "UTC", "LC_ALL": "C"},
        )
    except subprocess.TimeoutExpired:
        return {"error": "timeout", "seconds": time.perf_counter() - start, "cpu": None}
    elapsed = time.perf_counter() - start
    used = resource.getrusage(resource.RUSAGE_CHILDREN)
    consumed = used.ru_utime + used.ru_stime - cpu.ru_utime - cpu.ru_stime
    record = {"seconds": elapsed, "cpu": consumed}
    if child.returncode:
        return {**record, "error": child.stderr.decode(errors="replace")[-1200:]}
    try:
        result = json.loads(child.stdout)
        if stage == "probe":
            names = NAMES[case]
            if set(result["checks"]) != set(names) or any(
                type(v) is not bool for v in result["checks"].values()
            ):
                raise ValueError("probe output mismatch")
            record["bits"] = sum(1 << i for i, n in enumerate(names) if result["checks"][n])
        else:
            log = result.pop("log")
            record["log_digest"] = digest(log)
            if not result["passed"]:
                record["tail"] = log[-900:]
        record.update(result)
    except (ValueError, KeyError) as exc:
        record["error"] = str(exc)
    return record


def upstream_diff(case, tests):
    rows = json.loads((DATA / "upstream" / f"{case}.files").read_bytes())
    payload = []
    for item in rows:
        name = item["filename"]
        is_test = Path(name).name.startswith("test_") and name.endswith(".py")
        if case in TRANSFER or case in EXPANSION:
            # Apply all upstream test fixtures. The positive control may
            # need source files that were not editable by the agents.
            is_test = "tests" in Path(name).parts
            wanted = name.endswith(".py") and is_test == tests
        else:
            wanted = is_test if tests else name in CASES[case]
        if wanted:
            payload.append(f"--- a/{name}\n+++ b/{name}\n" + item["patch"] + "\n")
    if not payload:
        raise ValueError(f"no matching patch for {case}, tests={tests}")
    return "".join(payload).encode()


def apply_bytes(root, patch):
    git(root, "apply", "--no-index", "--whitespace=nowarn", "-", data=patch)


def read(root, case):
    return {name: (root / name).read_bytes().decode() for name in CASES[case]}


@contextmanager
def checkout(case, *, tests):
    with tempfile.TemporaryDirectory(prefix="mosaic-bench-") as directory:
        root = Path(directory).resolve()
        unpack(case, root, include_tests=tests)
        if tests:
            apply_bytes(root, upstream_diff(case, True))
        yield root


def calibrate(case):
    lock = manifest(expanded=case in EXPANSION)
    prepare(lock, case)
    info = {}
    for tests, stage in [(False, "probe"), (True, "oracle")]:
        with checkout(case, tests=tests) as root:
            info.setdefault("base", digest(read(root, case)))
            before = run(case, root, stage)
            apply_bytes(root, upstream_diff(case, False))
            after = run(case, root, stage)
            info[stage] = {"negative": before, "positive": after}
    target = (1 << len(NAMES[case])) - 1
    p, o = info["probe"], info["oracle"]
    info["eligible"] = bool(
        p["negative"].get("bits") is not None
        and p["negative"]["bits"] != target
        and not p["negative"]["errors"].get("load")
        and p["positive"].get("bits") == target
        and o["negative"].get("passed") is False
        and o["negative"].get("executed", 0) > 0
        and o["positive"].get("passed") is True
    )
    return info


def checked(case):
    try:
        rec = calibrate(case)
        summary = [
            rec["eligible"],
            rec["probe"]["negative"].get("bits"),
            rec["probe"]["positive"].get("bits"),
            rec["oracle"]["negative"].get("passed"),
            rec["oracle"]["positive"].get("passed"),
        ]
    except Exception:  # noqa: BLE001 - record every setup failure before the next case
        rec = {"eligible": False, "exception": traceback.format_exc()}
        summary = [rec["exception"][-320:]]
    (DATA / "controls" / f"{case}.json").write_text(json.dumps(rec, indent=2) + "\n")
    print(case, *summary, flush=True)


if __name__ == "__main__":
    (DATA / "controls").mkdir(parents=True, exist_ok=True)
    with concurrent.futures.ProcessPoolExecutor(3) as pool:
        list(pool.map(checked, sys.argv[1:] or HISTORICAL))
