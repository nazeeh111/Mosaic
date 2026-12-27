"""Post-selection checks against real PHP data provider inputs and localized intervals."""

from __future__ import annotations

import argparse
import json
import resource
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from mosaic.edits import Space
from mosaic.workspace import digest

from . import php_runtime as php
from .cross_language import load
from .evidence import read, save
from .languages import FIXTURES, ROOT, config, launch
from .multilingual import LOCK, PUBLIC
from .sources import apply, source
from .study import atomic, patch

CONTRACT = FIXTURES.with_name("php-tests.json")
DRIVER = FIXTURES / "upstream.php"


def support(case, folder):
    data = read(CONTRACT)[case]
    pin = read(LOCK)
    url = f"{PUBLIC}/SWE-bench/swe-bench-multilingual-tasks/{pin['task_repo']}/tasks/{case}"
    specs = {}
    for file in ("test.patch", "tests.json"):
        specs[file] = source(f"{url}/{file}", data[file], ROOT / "tasks" / case / file)
    loader, _, _ = (FIXTURES / "replay.php").read_text().partition("[, $root, $key, $path, $stage]")
    (folder / "support.php").write_text(loader)
    shutil.copyfile(DRIVER, folder / DRIVER.name)
    if case != php.CARBON:
        p = config()[case]
        file = "StatementIndentationFixerTest.php"
        path = "tests/Fixer/Whitespace/" + file
        original = source(
            f"{PUBLIC}/{p['repo']}/{p['base']}/{path}", data["provider"], php.CACHE / case / file
        )
        provider = apply({path: original.decode()}, specs["test.patch"].decode())
        (folder / "provider.php").write_text(provider[path])
    return json.loads(specs["tests.json"])


def trial(case, runtime, folder, tree, gold, labels):
    cmd, original, reference = runtime
    data = next(iter(tree.values())).encode()
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    start = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="php-vector-") as tmp:
        path = Path(tmp) / "active.php"
        path.write_bytes(data)
        try:
            proc = launch(
                tmp,
                *cmd,
                "-d",
                "max_execution_time=120",
                "-d",
                "memory_limit=128M",
                folder / DRIVER.name,
                reference if gold else original,
                case,
                path,
            )
        except subprocess.TimeoutExpired:
            proc = None
        if path.read_bytes() != data:
            raise ValueError("candidate changed during test")
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    row = {
        "seconds": time.monotonic() - start,
        "cpu": after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime,
    }
    if proc is None or proc.returncode:
        if proc is not None and proc.returncode == 7:
            return {**row, "status": "build"}
        if proc is not None:
            print(
                case, "unexpected", proc.returncode, (proc.stdout + proc.stderr)[:400], flush=True
            )
        return {**row, "status": "unknown"}
    debug, _, output = proc.stdout.rstrip().rpartition(b"\n")
    results = json.loads(output)
    if not results or any(type(v) is not bool for v in results.values()):
        raise ValueError("malformed observations")
    failed = [name for name, status in results.items() if not status]
    record = {
        **row,
        "status": "measured",
        "extra_stdout": len(debug),
        "failed": failed,
        "count": len(results),
    }
    if case == php.CARBON:
        # PHP reports DateInterval equality as unsupported. Retain both results
        # separately from the localization and serialization assertions.
        comparison = {k: v for k, v in results.items() if k.endswith(" equality")}
        checks = {k: v for k, v in results.items() if k not in comparison}
        return {
            **record,
            "equality": comparison,
            "failed": [k for k, v in checks.items() if not v],
            "count": len(checks),
            "target": len(checks) == 11 and all(checks.values()),
            "preserved": None,
        }
    target = set(labels["FAIL_TO_PASS"])
    history = {k for k in labels["PASS_TO_PASS"] if " with data set " in k}
    if not target | history <= results.keys():
        raise ValueError(f"missing vectors {sorted((target | history) - results.keys())[:2]}")
    return {
        **record,
        "targets": len(target),
        "history": len(history),
        "target": not target.intersection(failed),
        "preserved": not history.intersection(failed),
    }


def measure(case, folder, root, stage):
    base, states, ref, episode = load(case)
    labels = support(case, folder)
    runtime = php.prepare(case, folder)
    pin = {
        "case": case,
        "patch": read(LOCK)["reference"][case],
        "base": digest(base),
        "runner": digest(runtime[0][0].read_bytes()),
        "scripts": {
            f.name: digest(f.read_bytes())
            for f in [
                DRIVER,
                CONTRACT,
                Path(__file__),
                FIXTURES / "replay.php",
                php.LOCK,
                Path(php.__file__),
            ]
        },
    }
    root.mkdir(parents=True, exist_ok=True)
    if (root / "pin.json").exists() and read(root / "pin.json") != pin:
        raise ValueError("changed follow-up")
    atomic(root / "pin.json", pin)
    if ref is None:
        raise ValueError("missing reference")

    def observe(tree, role):
        key = digest(tree)
        dest = root / f"{role}-{key}.json"
        if not dest.exists():
            row = trial(case, runtime, folder, tree, role == "reference", labels)
            row.update(tree=key, role=role, patch=digest(patch(base, tree)))
            atomic(dest, row)
        data = read(dest)
        if data["tree"] != key or data["role"] != role:
            raise ValueError("observation changed")
        return data

    negative = observe(base, "base")
    positive = observe(ref, "reference")
    print(
        case,
        "controls",
        [(r.get("count"), r.get("target"), len(r.get("failed", []))) for r in [negative, positive]],
        flush=True,
    )
    calibrated = (
        negative.get("target") is False
        and positive.get("target") is True
        and not positive["failed"]
    )
    info = {
        "case": case,
        "pin": digest(pin),
        "controls": [negative, positive],
        "calibrated": calibrated,
        "terminal": episode["terminal"],
    }
    if not calibrated or stage == "control":
        atomic(root / "controls.json", info)
        return
    info["inputs"] = {k: observe(v, "input") for k, v in states.items()}
    print(
        case,
        "input failures",
        [len(v.get("failed", [])) for v in info["inputs"].values()],
        flush=True,
    )
    atomic(root / "inputs.json", info)
    if stage == "inputs":
        return
    extra = {}
    space = Space(base, list(states.values()))
    masks, whole = space.universe()
    if not whole:
        raise ValueError("unbounded")
    for mask in masks:
        tree = space.render(mask)
        key = digest(tree)
        if key == digest(base) or key in states or key in extra:
            continue
        row = observe(tree, "extra")
        if row.get("target") and not row["failed"]:
            applied = apply(base, patch(base, tree).decode())
            if applied != tree:
                raise ValueError("Git mismatch")
            row["repeat"] = observe(applied, "repeat")
        extra[key] = row
        if len(extra) % 50 == 0:
            print(case, "extra", len(extra), flush=True)
    info["extra"] = extra
    print(case, "exhausted", len(extra), flush=True)
    atomic(root / "results.json", info)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=["control", "inputs", "enumerate", "evidence"])
    p.add_argument("cases", nargs="*")
    p.add_argument("--root", type=Path, default=ROOT / "php-reference")
    args = p.parse_args()
    cases = args.cases or list(php.CASES)
    if set(cases) - php.CASES.keys():
        p.error("unknown case")
    if args.stage == "evidence":
        save(args.root / "summary.json", [read(args.root / c / "results.json") for c in php.CASES])
    else:
        for case in cases:
            with tempfile.TemporaryDirectory(prefix="php-upstream-") as tmp:
                measure(case, Path(tmp).resolve(), args.root / case, args.stage)


if __name__ == "__main__":
    main()
