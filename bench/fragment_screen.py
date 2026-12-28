"""Measure file observations from a pinned archive without executing its code."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import resource
import tempfile
import time
from pathlib import Path

from mosaic.adapters import _mini, import_trace
from mosaic.fragments import assemble
from mosaic.ledger import Ledger
from mosaic.workspace import git

from .evidence import read, require, save
from .multilingual import LOCK, PUBLIC, ROOT, eligible
from .sources import DATA, source

CASES = Path(__file__).with_name("fragment-inputs.json")
EXECUTABLE = ("jekyll__jekyll-8761", "jekyll__jekyll-8771", "fmtlib__fmt-3158", "fmtlib__fmt-3863")
PRICES = CASES.with_name("results") / "multilingual.json"
OUT = DATA / "fragments"


def now():
    child = resource.getrusage(resource.RUSAGE_CHILDREN)
    return time.perf_counter(), time.process_time() + child.ru_utime + child.ru_stime


def elapsed(start):
    wall, cpu = now()
    return {"wall": wall - start[0], "cpu": cpu - start[1]}


def inputs(case):
    pin = read(LOCK)
    entry = pin["inputs"][case]
    url = f"{PUBLIC}/SWE-bench/{pin['model']}/{pin['archive']}/{entry['trajectory']}"
    path = ROOT / entry["trajectory"]
    raw = source(url, entry["sha256"], path)
    return path, json.loads(raw)


def files(folder, case, *, support=False, gate=False):
    pin = read(CASES)[case]
    repo = f"{PUBLIC}/{pin['repo']}/{pin['base']}"
    task = f"SWE-bench/swe-bench-multilingual-tasks/{read(LOCK)['task_repo']}/tasks/{case}"
    for name, sha in pin["documents"].items():
        if gate or name in {"task.yaml", "problem_statement.md"}:
            dest = folder / "tasks" / case / name
            text = source(f"{PUBLIC}/{task}/{name}", sha, dest)
            if name == "task.yaml":
                lines = text.decode().splitlines()
                require(
                    {f"instance_id: {case}", f"repo: {pin['repo']}", f"base_commit: {pin['base']}"}
                    <= set(lines),
                    "wrong source identity",
                )
    selection = pin.get("support", {}) if support else pin["files"]
    return {
        p: source(f"{repo}/{p}", sha, folder / "files" / case / p).decode()
        for p, sha in selection.items()
    }


def check_blob(data, name):
    payload = data.encode()
    git_id = hashlib.sha1(b"blob %d\0" % len(payload) + payload).hexdigest()
    require(git_id.startswith(name), "Git index differs from recovered bytes")


def review(folder, case, path, pieces):
    base = files(folder, case)
    # Every fragment in this screen contains one ordinary modification.
    # Check the old and new blob IDs independently of patch application.
    by_label = {label: (patch, scope) for label, patch, scope in pieces}
    out = folder / "review" / case
    out.mkdir(parents=True, exist_ok=True)
    started = now()
    with tempfile.TemporaryDirectory(prefix="mosaic-archive-") as tmp:
        repo = Path(tmp)
        for name, text in base.items():
            dest = repo / name
            dest.parent.mkdir(exist_ok=True, parents=True)
            dest.write_bytes(text.encode())
        git(repo, "init", "-q")
        git(repo, "add", "-f", ".")
        git(repo, "-c", "user.name=Test", "-c", "user.email=test@localhost", "commit", "-qm", case)
        spec = {"version": 1, "paths": list(base), "checks": {"unused": ["false"]}, "goal": case}
        setup = elapsed(started)
        start = now()
        with Ledger(repo / "plain", repo, spec) as plain:
            import_trace(plain, "archive", path)
            originals = [s["tree"] for s in plain.snapshots()]
            for oid in originals:
                plain.tree(oid)
        strict = elapsed(start)
        start = now()
        with Ledger(repo / ".mosaic", repo, spec) as ledger:
            info = import_trace(ledger, "archive", path, fragments=True)
            snapshots = ledger.snapshots()
            complete, partial = {}, {}
            for snap in snapshots:
                part = ledger.observation(snap)
                if "fragment" in snap:
                    partial[snap["tree"]] = part
                else:
                    complete[snap["tree"]] = part
            timing = elapsed(start)
            require(list(complete) == list(dict.fromkeys(originals)), "complete pool changed")
            space, masks, _ = assemble(ledger, snapshots)
            normal = {p: {v, *(t[p] for t in complete.values())} for p, v in base.items()}
            events = []
            for snap in snapshots:
                label, key = snap["label"], snap["tree"]
                if "fragment" in snap:
                    patch, scope = by_label[label]
                    (p,) = partial[key]
                    require(scope == {p}, "not the selected file")
                    match = re.fullmatch(
                        r"index ([a-f0-9]+)\.\.([a-f0-9]+) 100(?:644|755)", patch.splitlines()[1]
                    )
                    require(match, "missing index")
                    check_blob(base[p], match[1])
                    check_blob(partial[key][p], match[2])
                    events.append(
                        {
                            "label": label,
                            "tree": key,
                            "path": p,
                            "new": partial[key][p] not in normal[p],
                        }
                    )
                (out / (label + ".patch")).write_bytes(ledger.ws.patch(space.render(masks[key])))
            material = {"originals": list(complete.values()), "fragments": list(partial.values())}
            (out / "sources.json").write_text(json.dumps(material, sort_keys=True))
            return {
                "inputs": list(complete),
                "events": events,
                "rejected": info["rejected"],
                "truncated": info["truncated_fragments"],
                "edits": len(space.items),
                "additional": len({e["tree"] for e in events if e["new"]}),
                "capture": timing,
                "strict": strict,
                "setup": setup,
            }


def screen(folder):
    if (folder / "screen.json").exists():
        raise ValueError("use a new screen destination")
    prices = read(PRICES)["cases"]
    result = {}
    for case in read(LOCK)["inputs"]:
        start = now()
        path, data = inputs(case)
        paths = eligible(data["info"]["submission"])
        parts = []
        full, _ = _mini(data, paths, fragments=parts)
        charges = {k: prices[case][k] for k in ("calls", "reported_usd", "observed_span_s")}
        result[case] = dict(
            **charges, complete_events=len(full), partial_events=len(parts), scan=elapsed(start)
        )
        if parts:
            require(set(paths) == set(read(CASES)[case]["files"]), "scope mismatch")
            row = review(folder, case, path, parts)
            result[case].update(row)
            print(case, len(parts), row["additional"], row["rejected"], flush=True)
    require(
        {k for k, v in result.items() if v["partial_events"]} == read(CASES).keys(), "screen drift"
    )
    save(folder / "screen.json", result)
    print(
        len(result),
        "episodes",
        sum(r.get("additional", 0) for r in result.values()),
        "new versions",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUT)
    screen(parser.parse_args().out)
