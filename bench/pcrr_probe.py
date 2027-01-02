"""Local native compatibility probe for the selected pinned regression benchmark.

The public task's test patch is already present in a disposable checkout.
Only explicitly selected production modules receive the candidate bytes.
"""

from __future__ import annotations

import contextlib
import importlib
import importlib.abc
import importlib.util
import json
import os
import sys
import traceback
from pathlib import Path


class Overlay(importlib.abc.MetaPathFinder):
    def __init__(self, root, files):
        self.sources = {
            p.removesuffix(".py").replace("/", "."): (p, root / p, body.encode())
            for p, body in files.items()
        }
        self.loaded = set()

    def find_spec(self, fullname, path=None, target=None):
        if fullname not in self.sources:
            return None
        label, dest, raw = self.sources[fullname]
        loaded = self.loaded

        class Patched(importlib.machinery.SourceFileLoader):
            def get_code(self, name):
                loaded.add(label)
                return self.source_to_code(raw, str(dest))

            def get_source(self, name):
                return importlib.util.decode_source(raw)

        return importlib.util.spec_from_file_location(
            fullname, dest, loader=Patched(fullname, str(dest))
        )


def algebra(task):
    sys.path[:0] = [str(Path.cwd()), task["dependencies"]]
    suite = importlib.import_module(task["modules"][0])
    passed = {}
    details = []
    skipped = []
    for name in task["names"]:
        fn = getattr(suite, name)
        if not callable(fn):
            raise TypeError("invalid test")
        try:
            fn()
        except Exception as exc:  # noqa: BLE001 - report individual test failures
            if type(exc).__name__ in {"XFail", "Skipped", "SkipTest", "XPass"}:
                skipped.append(name)
                continue
            passed[name] = False
            details.append(traceback.format_exc()[-1000:])
        else:
            passed[name] = True
    return {
        "labels": {k: k for k in task["names"]},
        "passed": passed,
        "failed": [k for k, v in passed.items() if not v],
        "skipped": skipped,
        "tail": "\n".join(details)[-9000:],
    }


def main(task):
    root = Path.cwd().resolve()
    overlay = Overlay(root, task["tree"])
    sys.meta_path.insert(0, overlay)
    if task["case"].startswith("django__"):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        from bench.partial_driver import exercise

        sys.path.pop(0)
        result = exercise(task)
    else:
        result = algebra(task)
    result["loaded"] = sorted(overlay.loaded)
    return result


if __name__ == "__main__":
    if not sys.flags.isolated or os.getenv("PYTHONPATH"):
        raise RuntimeError("use isolated Python")
    with contextlib.redirect_stdout(sys.stderr):
        reply = main(json.load(sys.stdin))
    print(json.dumps(reply, sort_keys=True))
