"""Reproduce a known-case recovery from three independently imported archives."""

from __future__ import annotations

import argparse
import json
import tempfile
import time
from pathlib import Path

from mosaic.adapters import import_trace
from mosaic.audit import audit
from mosaic.control import certify
from mosaic.engine import recover
from mosaic.ledger import Ledger
from mosaic.workspace import digest, git

from .probes import NAMES
from .sources import CASES, DATA, LOCK, PUBLIC, source, unpack
from .study import atomic
from .traces import MANIFEST
from .traces import PUBLIC as RECENT

CASE = "14315"
SOURCES = (
    "20260901_mini-v2.4.2_gemini-3-5-flash",
    "20241028_agentless-1.5_gpt4o",
    "20241125_marscode-agent-dev",
)
HERE = Path(__file__).parent.resolve()


def fetch():
    lock = json.loads(LOCK.read_bytes())
    meta = lock["tasks"][CASE]
    problem = meta["id"]
    sources = [(None, DATA / "new" / (CASE + ".traj.json"))]
    source(
        f"https://codeload.github.com/{meta['repo']}/tar.gz/{meta['base']}",
        meta["archive"],
        DATA / "upstream" / (CASE + ".tar.gz"),
    )
    key = json.loads(MANIFEST.read_bytes())["tasks"][CASE]["trace"]
    source(f"{RECENT}/trajs/{problem}.traj.json", key, sources[0][1])
    for name in SOURCES[1:]:
        where = DATA / "pred" / (name + ".jsonl")
        source(f"{PUBLIC}/{name}/all_preds.jsonl", lock["submissions"][name]["pred"], where)
        sources.append((problem, where))
    return meta, sources


def contract():
    base = {
        "version": 1,
        "goal": "Preserve inherited database shell settings and explicit overrides.",
        "paths": CASES[CASE],
        "timeout": 120,
    }

    def argv(file):
        return ["{python}", "-I", "-B", str(HERE / file)]

    return (
        {**base, "probe": {"argv": argv("django_probe.py"), "names": NAMES[CASE]}},
        {**base, "checks": {"database-client-matrix": argv("relay_gate.py")}},
    )


def stage():
    started = time.perf_counter()
    meta, sources = fetch()
    folder = Path(tempfile.mkdtemp(prefix="relay-", dir=DATA))
    root = folder / "checkout"
    with tempfile.TemporaryDirectory(prefix="mosaic-archive-") as tmp:
        unpack(CASE, Path(tmp), include_tests=False)
        for path in CASES[CASE]:
            dest = root / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes((Path(tmp) / path).read_bytes())
    (root / "django/__init__.py").write_bytes(b"")
    git(root, "init", "-q", "-b", "main")
    git(root, "add", "django")
    git(
        root,
        "-c",
        "user.name=Local",
        "-c",
        "user.email=test@localhost",
        "commit",
        "-qm",
        meta["base"],
    )
    spec, _ = contract()
    origins = []
    for i, (label, (problem, file)) in enumerate(zip(SOURCES, sources, strict=True)):
        with Ledger(folder / f"peer-{i}", root, spec) as log:
            receipt = import_trace(log, label, file, instance=problem)
            snapshots = log.snapshots()
            if receipt["rejected"] or len({s["tree"] for s in snapshots}) != 1:
                raise ValueError("unexpected archive contents")
            tree = log.tree(snapshots[-1]["tree"])
            delta = log.ws.patch(tree)
            (folder / f"donor-{i}.patch").write_bytes(delta)
            origins.append(
                {
                    "source": label,
                    "sha256": receipt["input_digest"],
                    "patch": digest(delta),
                    "tree": digest(tree),
                    "events": len(snapshots),
                    "reported_calls": receipt.get("api_calls"),
                    "trace_span_s": receipt.get("observed_span"),
                }
            )
            atomic(folder / f"peer-{i}.json", log.export())
    # Review uses the same materialized bytes that were previously graded.
    known = next(
        json.loads(line)
        for line in (HERE / "results" / "production.jsonl").read_bytes().splitlines()
        if json.loads(line)["instance"] == meta["id"]
    )
    if not all(
        s["tree"] in known["gates"] and not known["gates"][s["tree"]]["passed"] for s in origins
    ):
        raise ValueError("unexpected input trees")
    atomic(
        folder / "sources.json",
        {
            "sources": origins,
            "setup_seconds": time.perf_counter() - started,
            "base": known["base"],
            "task": meta,
        },
    )
    print("Prepared", folder, flush=True)
    return folder


def test(folder):
    folder = folder.resolve()
    spec, gate = contract()
    record = json.loads((folder / "sources.json").read_bytes())
    start = time.perf_counter()
    root = folder / "checkout"
    with Ledger(folder / "pooled", root, spec) as log:
        if digest(log.ws.base) != record["base"]:
            raise ValueError("wrong base")
        for i, origin in enumerate(record["sources"]):
            bundle = json.loads((folder / f"peer-{i}.json").read_bytes())
            if set(bundle["content"]["trees"]) != {origin["tree"]}:
                raise ValueError("bundle changed")
            log.ingest(bundle, "peer" + str(i))
            patch = (folder / f"donor-{i}.patch").read_bytes()
            if digest(patch) != origin["patch"] or digest(log.ws.apply(patch)) != origin["tree"]:
                raise ValueError("reviewed bytes changed")
        original = git(root, "status", "--porcelain")
        result, directory = recover(log, budget=12, seed=378)
        report = directory / "report.json"
        audit(log, report)
        if not result.get("new_over_failed_pool") or not result["cross_run_required"]:
            raise ValueError("no new multi-source result")
        receipt = certify(log, report, gate)
        if not receipt["new_over_failed_pool"] or len(receipt["inputs"]) != 3:
            raise ValueError("verification failed")
        if original or git(root, "status", "--porcelain") != original:
            raise ValueError("input checkout modified")
        payload = (directory / "solution.patch").read_bytes()
        git(root, "apply", "--check", "-", data=payload)
        item = {
            k: result[k]
            for k in (
                "tree",
                "patch_sha256",
                "budget",
                "attempts",
                "first_hit",
                "wall_seconds",
                "status",
                "donors",
                "single_deletion_minimal",
                "cost",
            )
        }
        item.update(gate=receipt, verified_seconds=time.perf_counter() - start)
        atomic(folder / "replay.json", {"inputs": record, "result": item})
        print("Inputs rejected individually", len(receipt["inputs"]))
        print("Independent 396-case checks", len(receipt["confirmations"]))
        print(
            "New queries", result["attempts"], "Model calls", result["cost"]["recovery_model_calls"]
        )
        print("Patch", directory / "solution.patch", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", type=Path, help="test a prepared directory in isolated copies")
    args = parser.parse_args()
    if args.verify:
        test(args.verify)
    else:
        where = stage()
        print("Review the three donor patches. To run the trusted checks:")
        print(f'python3 -B -m bench.relay --verify "{where}"')
