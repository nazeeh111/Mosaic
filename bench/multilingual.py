"""Data-only audit of a multilingual mini-SWE-agent trajectory archive."""

from __future__ import annotations

import argparse
import json
import re
import tempfile
from pathlib import Path

from mosaic.adapters import _mini, import_trace
from mosaic.edits import Space
from mosaic.ledger import Ledger
from mosaic.workspace import digest, git

from .sources import DATA, source
from .study import atomic

LOCK = Path(__file__).with_suffix(".json")
PUBLIC = "https://raw.githubusercontent.com"
ROOT = DATA / "sept2"


def eligible(patch):
    if not patch or len(patch) > 14_000:
        return []
    paths = re.findall(r"^\+\+\+ b/([^\t\n]+)", patch, re.MULTILINE)
    if len(paths) > 4 or any(
        re.search(r"(^|/)(test(s)?|docs?|spec|scripts)(/|[_.])", p, re.IGNORECASE) for p in paths
    ):
        return []
    if not all(
        re.search(r"\.(py|js|ts|jsx|tsx|cc|hpp|h|c|cpp|go|java|rs|rb|php)$", p) for p in paths
    ):
        return []
    return paths


def replay(instance, entry, archive):
    """Use the regular import path on a minimal Git base, executing no submission."""
    with tempfile.TemporaryDirectory(prefix="mosaic-data-") as tmp:
        repo = Path(tmp) / "source"
        for path, sha in entry["files"].items():
            payload = source(
                f"{PUBLIC}/{entry['repo']}/{entry['base']}/{path}",
                sha,
                ROOT / "files" / instance / path,
            )
            dest = repo / path
            dest.parent.mkdir(exist_ok=True, parents=True)
            dest.write_bytes(payload)
        git(repo, "init", "-q", "-b", "main")
        git(repo, "add", "-f", ".")
        git(
            repo,
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@localhost",
            "commit",
            "-qm",
            instance,
        )
        spec = {
            "version": 1,
            "goal": "Check retained source states",
            "paths": list(entry["files"]),
            "checks": {"unused": ["false"]},
        }
        with Ledger(Path(tmp) / "ledger", repo, spec) as log:
            record = import_trace(log, "original", archive)
            snapshots = log.snapshots()
            (terminal,) = [s["tree"] for s in snapshots if s["label"] == "terminal"]
            states = sorted({s["tree"] for s in snapshots} - {digest(log.ws.base)})
            space = Space(log.ws.base, [log.tree(k) for k in states])
            masks, complete = space.universe()
            additional = (
                {digest(space.render(m)) for m in masks} - set(states) - {digest(log.ws.base)}
            )
            return {
                "terminal": terminal,
                "states": states,
                "rejected": record["rejected"],
                "extra_trees": len(additional),
                "complete": complete,
                "edits": len(space.items),
            }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=ROOT / "retention.json")
    args = p.parse_args()
    pin = json.loads(LOCK.read_bytes())
    url = f"{PUBLIC}/SWE-bench/{pin['model']}/{pin['archive']}"
    meta = f"{PUBLIC}/SWE-bench/experiments/{pin['experiments']}/evaluation/multilingual/{pin['model']}"
    raw = source(f"{url}/all_preds.jsonl", pin["predictions"], ROOT / "all_preds.jsonl")
    labels = json.loads(
        source(
            f"{meta}/per_instance_details.json", pin["labels"], ROOT / "per_instance_details.json"
        )
    )
    rows = [json.loads(r) for r in raw.split(b"\n") if r.strip()]
    ids = {r["instance_id"] for r in rows}
    if len(rows) != len(ids) or not ids <= labels.keys():
        raise ValueError("ambiguous predictions")
    result = {
        "predictions": len(rows),
        "labels": len(labels),
        "missing_predictions": sorted(labels.keys() - ids),
        "reported_failure_usd": sum(v["cost"] for v in labels.values() if not v["resolved"]),
        "reported_failure_calls": sum(v["api_calls"] for v in labels.values() if not v["resolved"]),
        "reported_failures": sum(not entry["resolved"] for entry in labels.values()),
        "cases": {},
    }
    for row in rows:
        key, patch = row["instance_id"], row["model_patch"]
        if labels[key]["resolved"] or not (paths := eligible(patch)):
            continue
        item = pin["inputs"][key]
        rel = item["trajectory"]
        path = ROOT / rel
        trace = json.loads(source(f"{url}/{rel}", item["sha256"], path))
        if trace["info"]["submission"] != patch:
            raise ValueError("terminal bytes differ")
        events, info = _mini(trace, paths)
        if info["api_calls"] != labels[key]["api_calls"]:
            raise ValueError("trace call count differs from upstream label")
        cleaned = info.get("shell_diagnostic_removed", [])

        def count(before, events=events, cleaned=cleaned, paths=paths):
            return len(
                {
                    digest(text.encode())
                    for label, text in events
                    if text
                    and len(text) <= 14000
                    and (not before or label == "terminal" or label not in cleaned)
                    and set(re.findall(r"^\+\+\+ b/([^\t\n]+)", text, re.MULTILINE)) <= set(paths)
                }
            )

        detail = result["cases"][key] = {
            "before": count(True),
            "after": count(False),
            "cleaned": len(cleaned),
            "calls": info["api_calls"],
            "observed_span_s": info["observed_span"],
            "reported_usd": labels[key]["cost"],
        }
        if detail["after"] > 1:
            if set(item["files"]) != set(paths):
                raise ValueError("scope differs")
            task = f"tasks/{key}/task.yaml"
            config = (
                source(
                    f"{PUBLIC}/SWE-bench/swe-bench-multilingual-tasks/{pin['task_repo']}/{task}",
                    item["config"],
                    ROOT / task,
                )
                .decode()
                .splitlines()
            )
            if not {
                f"base_commit: {item['base']}",
                f"repo: {item['repo']}",
                f"instance_id: {key}",
            } <= set(config):
                raise ValueError("incorrect base")
            detail.update(replay(key, item, path))
            print(key, detail["before"], detail["after"], len(detail["states"]), flush=True)
    if result["cases"].keys() != pin["inputs"].keys():
        raise ValueError("screen changed")
    atomic(args.out, result)


if __name__ == "__main__":
    main()
