"""Inspect the two September archives using public test reports, without running patches."""

from __future__ import annotations

import concurrent.futures
import hashlib
import json
import urllib.request
from collections import Counter
from pathlib import Path

from .evidence import save
from .sources import DATA, source

LOCK = Path(__file__).with_name("regression-states.json")
PUBLIC = "https://raw.githubusercontent.com/SWE-bench"


def classify(report):
    if report.get("resolved") is True:
        return "inconsistent"
    if report.get("infra_failure"):
        return "infrastructure"
    if report.get("patch_successfully_applied") is not True:
        return "unapplied"
    tests = report.get("tests_status") or {}
    groups = [tests.get(k, {}) for k in ("FAIL_TO_PASS", "PASS_TO_PASS")]
    if any(not isinstance(g.get(n), list) for g in groups for n in ("success", "failure")):
        return "missing_tests"
    target, regression = groups
    if not target["success"] and not target["failure"]:
        return "empty_target"
    if target["failure"]:
        return "both" if regression["failure"] else "target"
    return "regression" if regression["failure"] else "no_failure_listed"


def inspect(folder, archive, key, meta):
    row = {"calls": meta.get("api_calls"), "reported_usd": meta.get("cost")}
    sha = archive["available"].get(key)
    if not sha:
        return {**row, "status": "no_report"}
    path = folder / (key + ".json")
    if path.exists():
        data = path.read_bytes()
    else:
        url = f"{PUBLIC}/{archive['repo']}/{archive['revision']}/logs/{key}/report.json"
        with urllib.request.urlopen(url, timeout=60) as response:
            data = response.read(8_000_000)
    if hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest() != sha:
        raise ValueError("report does not match public Git blob")
    if not path.exists():
        path.write_bytes(data)
    report = json.loads(data)[key]
    row["status"] = classify(report)
    for k, g in (report.get("tests_status") or {}).items():
        if k in ("FAIL_TO_PASS", "PASS_TO_PASS"):
            row[k] = {s: len(g[s]) for s in ("success", "failure") if isinstance(g.get(s), list)}
    return row


def main():
    pin = json.loads(LOCK.read_bytes())
    result = {}
    for name, archive in pin["archives"].items():
        folder = DATA / "regression-states" / name
        url = f"{PUBLIC}/experiments/{pin['experiments']}/evaluation/{name}/{archive['repo']}"
        reports = json.loads(
            source(f"{url}/per_instance_details.json", archive["labels"], folder / "labels.json")
        )
        failures = {k: v for k, v in reports.items() if not v["resolved"]}
        if archive["available"].keys() - failures.keys():
            raise ValueError("population changed")
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            jobs = {
                key: pool.submit(inspect, folder, archive, key, r) for key, r in failures.items()
            }
            result[name] = {key: j.result() for key, j in jobs.items()}
        print(
            name,
            len(reports),
            len(failures),
            Counter(v["status"] for v in result[name].values()),
            flush=True,
        )
    save(DATA / "regression-states" / "summary.json", result)


if __name__ == "__main__":
    main()
