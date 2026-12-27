"""Explain the two different outcomes of one sealed SymPy merge on issue 14531."""

from __future__ import annotations

import json
import os
import resource
import subprocess
import time

from mosaic.workspace import digest

from .bounds import HERE, choices
from .native import apply_bytes, checkout, python, read, upstream_diff
from .sources import DATA, build_pool, candidates, manifest, prepare
from .study import atomic, patch

CASE = "14531"
TREE = "1e4e7816a89d2f54cd6392e887c1ac5c155796f23732b389358047ea62a0cf64"

# The original evaluation used -I, which ignores PYTHONHASHSEED. Here use
# -sS and replace the working-directory import with only the pinned sources.
SCRIPT = """
import json, sys
sys.path[:1] = sys.argv[1:3]
from sympy import Eq
from sympy.abc import x, y
from sympy.printing.python import python
from sympy.printing.tests.test_python import test_python_relational
expr = Eq(x, y)
try:
    test_python_relational()
    ok = True
except AssertionError:
    ok = False
print(json.dumps(dict(passed=ok, order=list(map(str, expr.free_symbols)),
                      printed=python(expr).splitlines())))
"""


def observe(root, seed):
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    began = time.perf_counter()
    run = subprocess.run(
        [python(CASE), "-sSB", "-c", SCRIPT, root, DATA / "deps"],
        env={
            "PATH": os.defpath,
            "HOME": str(root),
            "LANG": "C",
            "TZ": "UTC",
            "PYTHONHASHSEED": str(seed),
        },
        cwd=root,
        capture_output=True,
        timeout=300,
        check=False,
    )
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    if run.returncode:
        raise ValueError(run.stderr[-600:])
    return {
        "seconds": time.perf_counter() - began,
        "cpu": after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime,
        **json.loads(run.stdout),
    }


def main():
    pin = manifest()
    prepare(pin, CASE)
    history = (HERE / "results" / "bounds.jsonl").read_bytes().splitlines()
    (previous,) = [r for r in map(json.loads, history) if TREE in r["disagreements"]]
    pool = candidates(pin, [CASE])[CASE]
    out = DATA / "order-check"
    out.mkdir(exist_ok=True)
    with checkout(CASE, tests=False) as root:
        base, inputs = build_pool(CASE, root, pool)
        proposals, _ = choices(base, inputs, pool)
        target = patch(base, proposals[TREE])
        if digest(target) != previous["extra"][TREE]["patch"]:
            raise ValueError("different patch")
    answers = {}
    for role, delta in [("upstream", upstream_diff(CASE, False)), ("merge", target)]:
        with checkout(CASE, tests=True) as root:
            apply_bytes(root, delta)
            key = digest(read(root, CASE))
            if role == "merge" and key != TREE:
                raise ValueError("wrong git replay")
            for seed in range(8):
                path = out / f"{role}-{seed}.json"
                ident = {"role": role, "seed": seed, "tree": key, "script": digest(SCRIPT)}
                if path.exists():
                    result = json.loads(path.read_bytes())
                    if result["identity"] != ident:
                        raise ValueError("changed trial")
                else:
                    result = {"identity": ident, **observe(root, seed)}
                    if digest(read(root, CASE)) != key:
                        raise ValueError("source changed")
                    atomic(path, result)
                answers[f"{role}-{seed}"] = result
                print(role, seed, result["order"], result["passed"], flush=True)
    atomic(out / "results.json", answers)


if __name__ == "__main__":
    main()
