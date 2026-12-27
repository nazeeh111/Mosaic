"""Challenge the two positive development cases with extra reference comparisons.

Run after both historical and production trials. Only the post-selection
audit has access to the upstream implementation or these new observations.
"""

from __future__ import annotations

import json
import os
import resource
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

from mosaic.edits import Space, bits
from mosaic.workspace import digest

from .native import apply_bytes, checkout, python, read, run, upstream_diff
from .sources import DATA, LOCK, build_pool, candidates, prepare
from .study import atomic, patch

SCRIPT = Path(__file__).with_name("challenge_cases.py").resolve()


def execute(case, root, script=SCRIPT):
    start = time.perf_counter()

    def cpu():
        r = resource.getrusage(resource.RUSAGE_CHILDREN)
        return r.ru_stime + r.ru_utime

    before = cpu()
    proc = subprocess.run(
        [python(case), "-I", "-B", str(script), case, str(root), str(DATA / "deps")],
        cwd=root,
        env={"PATH": os.defpath, "LANG": "C", "HOME": str(root), "TZ": "UTC"},
        timeout=300,
        capture_output=True,
        check=False,
    )
    timing = {"cpu": cpu() - before, "seconds": time.perf_counter() - start}
    if proc.returncode:
        raise ValueError(proc.stderr[-600:])
    return json.loads(proc.stdout), timing


def ablate(space, mask):
    """Withdraw one source operation while leaving the other choices fixed."""
    for bit in bits(mask):
        if bit in space.recipes:
            host, undo = space.recipes[bit]
            yield host, mask ^ bit
            yield undo, (mask ^ bit) | host
        else:
            yield bit, space.drop(mask, bit)


def explore(case):
    out = DATA / "challenge" / case
    out.mkdir(parents=True, exist_ok=True)
    lock = json.loads(LOCK.read_bytes())
    prepare(lock, case)
    pool = candidates(lock, [case])[case]
    origins = {}
    variants = {}
    deletion = {}
    with checkout(case, tests=False) as root:
        base, inputs = build_pool(case, root, pool)
        for name in ("development-recheck", "production"):
            folder = DATA / name / case
            study = json.loads((folder / "result.json").read_bytes())
            if study["pool"] != pool or not study["all_inputs_failed"]:
                raise ValueError("changed input")
            for method in study["methods"]:
                if not method["novel"]:
                    continue
                key = method["solution"]
                payload = (folder / (key + ".patch")).read_bytes()
                if digest(payload) != study["tests"][key]["patch"]:
                    raise ValueError("winning bytes changed")
                if key not in variants:
                    apply_bytes(root, payload)
                    tree = read(root, case)
                    if digest(tree) != key:
                        raise ValueError("wrong applied content")
                    variants[key] = tree
                    for path, text in base.items():
                        (root / path).write_bytes(text.encode())
                origins[name + "/" + method["method"]] = key
    # The actual experiment masks refer to the same vocabulary up to
    # and including inversions. No current search procedure is invoked.
    space = Space(base, list(inputs.values()))
    main = study["methods"][0]
    if main["method"] != "adaptive" or digest(space.render(main["winner"])) != main["solution"]:
        raise ValueError("cannot resolve retained edit coordinates")
    for bit, mask in ablate(space, main["winner"]):
        if not space.valid(mask):
            raise ValueError("structural intervention invalid")
        tree = space.render(mask)
        key = digest(tree)
        variants[key] = tree
        deletion[str(bit)] = {"sources": main["donors"][str(bit)], "tree": key}
    if set(deletion) != set(main["donors"]):
        raise ValueError("missing intervention")
    with checkout(case, tests=False) as root:
        apply_bytes(root, upstream_diff(case, False))
        reference, timing = execute(case, root)
    groups = Counter(r[0] for r in reference)
    if not reference or any(r[1] != "value" for r in reference):
        raise ValueError("non-evaluable reference")
    print(case, "reference", dict(groups), flush=True)
    pin = {
        "script": digest(SCRIPT.read_bytes()),
        "revision": lock["tasks"][case],
        "answers": origins,
        "reference": digest(reference),
        "removals": deletion,
    }
    identity = out / "identity.json"
    if identity.exists() and json.loads(identity.read_bytes()) != pin:
        raise ValueError("challenge changed, choose a fresh data directory")
    atomic(identity, pin)
    rows = {}
    with checkout(case, tests=True) as root:
        for key, tree in {digest(base): base, **variants}.items():
            cache = out / (key + ".json")
            if cache.exists():
                rows[key] = json.loads(cache.read_bytes())
                continue
            if read(root, case) != base:
                raise ValueError("different base")
            payload = patch(base, tree)
            if payload:
                apply_bytes(root, payload)
            if digest(read(root, case)) != key:
                raise ValueError("different candidate")
            answers, charge = execute(case, root)
            misses = Counter(a[0] for a, b in zip(reference, answers, strict=True) if a != b)
            evidence = {**charge, "mismatches": dict(misses), "observations": digest(answers)}
            # The trials already rechecked the solutions individually.
            if key in {a["tree"] for a in deletion.values()}:
                result = run(case, root, "oracle")
                if "error" in result:
                    raise ValueError(result["error"])
                evidence["upstream"] = {
                    k: result[k] for k in ("executed", "passed", "skipped", "cpu", "seconds")
                }
            if digest(read(root, case)) != key:
                raise ValueError("checker edited a source")
            rows[key] = evidence
            atomic(cache, evidence)
            print(
                case,
                key[:9],
                sum(misses.values()),
                evidence.get("upstream", {}).get("passed"),
                flush=True,
            )
            for p, text in base.items():
                (root / p).write_bytes(text.encode())
    if not rows[digest(base)]["mismatches"]:
        raise ValueError("weak comparison")
    atomic(
        out / "result.json",
        {**pin, "base": digest(base), "groups": groups, "timing": timing, "cases": rows},
    )


if __name__ == "__main__":
    for case in sys.argv[1:] or ["14315", "19783"]:
        explore(case)
