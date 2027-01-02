"""Profile only the submitted program on the public subset."""

from __future__ import annotations

import contextlib
import json
import os
import sys
from pathlib import Path


def run(task):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from bench.pcrr_probe import Overlay, algebra
    from mosaic.context_probe import Context

    sys.path.pop(0)
    root = Path.cwd().resolve()
    overlay = Overlay(root, task["tree"])
    sys.meta_path.insert(0, overlay)
    if task["case"].startswith("django__"):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        from bench import partial_driver

        sys.path.pop(0)
        partial_driver.Coverage = Context
        result = partial_driver.exercise(task)
    else:
        profile = Context(root, task["coverage"])
        result = {"labels": {}, "passed": {}, "skipped": [], "failed": []}
        algebra({**task, "names": []})  # Import outside the first test.
        for name in task["names"]:
            with profile.test(sorted(task["names"]).index(name)):
                row = algebra({**task, "names": [name]})
            for k in ("labels", "passed"):
                result[k].update(row[k])
            for k in ("skipped", "failed"):
                result[k].extend(row[k])
        result["profile"] = profile.data
    result["loaded"] = sorted(overlay.loaded)
    return result


if __name__ == "__main__":
    if not sys.flags.isolated or os.getenv("PYTHONPATH"):
        raise RuntimeError("use isolated Python")
    with contextlib.redirect_stdout(sys.stderr):
        reply = run(json.load(sys.stdin))
    print(json.dumps(reply, sort_keys=True))
