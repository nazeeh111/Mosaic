"""Independently syntax-check every ungraded PHP composition with the pinned CLI."""

from __future__ import annotations

import argparse
import re
import subprocess
import tempfile
import time
from pathlib import Path

from mosaic.edits import Space
from mosaic.workspace import digest

from . import php_runtime as php
from .cross_language import load
from .evidence import read, save
from .languages import ROOT, launch

CASE = "php-cs-fixer__php-cs-fixer-7663"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT / "php-vectors2")
    args = parser.parse_args()
    history = read(args.root / CASE / "results.json")
    if not history["calibrated"]:
        raise ValueError("reference or base did not calibrate")
    pending = {k for k, r in history["extra"].items() if r["status"] == "unknown"}
    base, states, fixed, _ = load(CASE)
    space = Space(base, list(states.values()))
    masks, full = space.universe()
    if not full:
        raise ValueError("incomplete vocabulary")
    check = {"base": base, "reference": fixed}
    for mask in masks:
        tree = space.render(mask)
        key = digest(tree)
        if key in pending:
            check[key] = tree
    if set(check) - {"base", "reference"} != pending:
        raise ValueError("missing bytes")
    with tempfile.TemporaryDirectory(prefix="mosaic-lint-") as temp:
        folder = Path(temp).resolve()
        cmd, _, _ = php.prepare(CASE, folder)
        if digest(cmd[0].read_bytes()) != read(args.root / CASE / "pin.json")["runner"]:
            raise ValueError("use the same PHP executable")
        files = {k: folder / (k + ".php") for k in check}
        for k, p in files.items():
            p.write_bytes(next(iter(check[k].values())).encode())
        results = []
        for batch in [sorted(files), sorted(files, reverse=True)]:
            t = time.monotonic()
            proc = launch(folder, *cmd, "-l", *[files[k].name for k in batch])
            elapsed = time.monotonic() - t
            if proc.returncode not in (0, 1, 255):
                raise subprocess.CalledProcessError(proc.returncode, "php -l")
            rows = {}
            text = (proc.stdout + b"\n" + proc.stderr).decode(errors="replace")
            for k, path in files.items():
                passed = bool(
                    re.search(
                        r"^No syntax errors detected in " + re.escape(path.name) + r"$",
                        text,
                        re.MULTILINE,
                    )
                )
                failed = bool(
                    re.search(r"^Errors parsing " + re.escape(path.name) + r"$", text, re.MULTILINE)
                )
                if passed == failed:
                    raise ValueError(f"cannot classify {k}, requires multi-file php -l")
                rows[k] = passed
                if path.read_bytes() != next(iter(check[k].values())).encode():
                    raise ValueError("lint changed source")
            if not rows["base"] or not rows["reference"]:
                raise ValueError("control failure")
            results.append({"passed": rows, "seconds": elapsed, "exit": proc.returncode})
            print("syntax failures", sum(not v for v in rows.values()), flush=True)
    output = {"history": digest(history), "unknown": len(pending), "runs": results}
    save(args.root / "lint.json", output)


if __name__ == "__main__":
    main()
