"""Data-only end-to-end check on pinned public mini-SWE-agent trajectories."""

from __future__ import annotations

import json
import tarfile
import tempfile
from pathlib import Path

from mosaic.adapters import import_trace
from mosaic.ledger import Ledger
from mosaic.workspace import digest, git, path_ok

from .sources import DATA, LOCK, prepare, source

PIN = "2f6637a2557da1f7b5f2b583ab7090a077bbeed2"
PUBLIC = f"https://raw.githubusercontent.com/SWE-bench/20260901_mini-v2.4.2_gemini-3-5-flash/{PIN}"
MANIFEST = Path(__file__).with_name("traces.json")


def replay(case, details, entry, predictions):
    instance = details["id"]
    local = DATA / "new" / f"{case}.traj.json"
    source(f"{PUBLIC}/trajs/{instance}.traj.json", entry["trace"], local)
    paths = entry["paths"]
    if not all(path_ok(n) for n in paths):
        raise ValueError("bad trace manifest")
    with tempfile.TemporaryDirectory(prefix="mosaic-trace-") as temp:
        root = Path(temp).resolve()
        with tarfile.open(DATA / "upstream" / f"{case}.tar.gz") as archive:
            for member in archive:
                name = Path(*Path(member.name).parts[1:]).as_posix()
                if member.isfile() and name in paths:
                    path = root / name
                    path.parent.mkdir(exist_ok=True, parents=True)
                    path.write_bytes(archive.extractfile(member).read())
        git(root, "init", "-q", "-b", "main")
        git(root, "add", "--", *paths)
        git(
            root,
            "-c",
            "user.name=Local",
            "-c",
            "user.email=local@localhost",
            "commit",
            "-qm",
            instance,
        )
        # Deliberately inert. This is an ingestion check, not a solver result.
        spec = {"version": 1, "goal": instance, "paths": paths, "checks": {"unused": ["false"]}}
        with Ledger(root / ".mosaic", root, spec) as ledger:
            summary = import_trace(ledger, "trajectory", local)
            import_trace(ledger, "prediction", predictions, instance=instance)
            events = ledger.snapshots()
            terminal = [e["tree"] for e in events if e["label"] == "terminal"]
            if len(terminal) != 2 or terminal[0] != terminal[1]:
                raise ValueError(f"terminal mismatch on {instance}")
            distinct = {e["tree"] for e in events}
            prior = distinct - {terminal[0], digest(ledger.ws.base)}
            return {
                **summary,
                "terminal_tree": terminal[0],
                "distinct_abandoned": len(prior),
                "abandoned": sorted(prior),
            }


def main():
    lock = json.loads(LOCK.read_text())
    manifest = json.loads(MANIFEST.read_text())
    pred = DATA / "new.jsonl"
    source(f"{PUBLIC}/all_preds.jsonl", manifest["predictions"], pred)
    results = {}
    for case, entry in manifest["tasks"].items():
        prepare(lock, case)
        results[case] = replay(case, lock["tasks"][case], entry, pred)
        print(case, results[case]["accepted"], results[case]["distinct_abandoned"], flush=True)
    (DATA / "trace-results.json").write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    main()
