"""Reconstruct published answers without importing Mosaic or running a search.

By default only parse pinned inputs and apply Git patches. --execute runs
reviewed code locally. See RECONSTRUCTION.md for preparation and limits.
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"


def read(path):
    return json.loads(path.read_bytes())


def sha(data):
    if not isinstance(data, bytes):
        data = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(data).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verified(path, key):
    payload = path.read_bytes()
    require(sha(payload) == key, f"source mismatch at {path}")
    return payload


def identity(tree):
    return sha({name: data.decode() for name, data in tree.items()})


def put(root, tree):
    for name, data in tree.items():
        path = root / name
        require(path.resolve().is_relative_to(root.resolve()), "path outside checkout")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def files(root, names):
    return {name: (root / name).read_bytes() for name in names}


def environment(root):
    return {
        "LANG": "C",
        "LC_ALL": "C",
        "TZ": "UTC",
        "HOME": str(root),
        "PATH": os.environ.get("PATH", os.defpath),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
    }


def apply(root, delta, scope):
    """Check Git's interpretation of the paths before applying a patch."""
    cmd = ["git", "apply", "--no-index", "--whitespace=nowarn"]
    for flags in (["--numstat", "-z"], []):
        report = subprocess.run(
            [*cmd, *flags, "-"],
            input=delta,
            env=environment(root),
            cwd=root,
            timeout=30,
            capture_output=True,
            check=True,
        )
        if flags:
            touched = {
                row.split(b"\t", 2)[-1].decode() for row in report.stdout.split(b"\0") if row
            }
            require(touched and touched <= set(scope), "unexpected path in Git patch")
    require(
        all((root / name).is_file() and not (root / name).is_symlink() for name in scope),
        "unexpected file type",
    )


def segment(data, bounds):
    lo, hi = bounds
    require(type(lo) is int and type(hi) is int and 0 <= lo <= hi <= len(data), "bad interval")
    return data[lo:hi]


def reconstruct(base, donors, recipe, omit=None):
    """Splice nonoverlapping, half-open byte ranges from the original submissions."""
    output = {}
    for name, original in base.items():
        result, pos = bytearray(), 0
        for op in recipe:
            if name != op["file"] or op["donor"] == omit:
                continue
            lo, hi = op["into"]
            result.extend(segment(original, (pos, lo)))
            segment(original, (lo, hi))
            payload = segment(donors[op["donor"]][name], op["span"])
            undo = op.get("undo")
            if undo and undo["donor"] != omit:
                require(
                    undo["file"] == name and lo <= undo["into"][0] <= undo["into"][1] <= hi,
                    "undo must lie inside host",
                )
                token = segment(donors[undo["donor"]][name], undo["span"])
                require(token and payload.count(token) == 1, "ambiguous undo")
                payload = payload.replace(token, segment(original, undo["into"]))
            result.extend(payload)
            pos = hi
        result.extend(original[pos:])
        output[name] = bytes(result)
    require(all(op["file"] in base for op in recipe), "unknown destination")
    return output


def export(base, answer):
    """These selected tasks modify existing UTF-8 files with final newlines."""
    delta = []
    for name in sorted(base):
        if answer[name] == base[name]:
            continue
        delta.append(f"diff --git a/{name} b/{name}\n".encode())
        delta.extend(
            difflib.diff_bytes(
                difflib.unified_diff,
                base[name].splitlines(True),
                answer[name].splitlines(True),
                ("a/" + name).encode(),
                ("b/" + name).encode(),
            )
        )
    return b"".join(delta)


def records(case):
    forms = case == "14631"
    study = RESULTS / ("transfer.jsonl" if forms else "production.jsonl")
    (row,) = (
        r
        for r in map(json.loads, study.read_bytes().splitlines())
        if r["instance"].endswith("-" + case)
    )
    if forms:
        data = read(RESULTS / "followups.json")[case]
        programs = {"first": data["first"]["search"], "solution": data["revised"]["search"]}
        expected = {k: (v["tree"], v["patch_sha256"]) for k, v in programs.items()}
        receipt = data["revised"]["gate"]
        failed = {r["tree"] for r in receipt["inputs"] if r["passed"] is False and not r["error"]}
        require(
            receipt["new_over_failed_pool"]
            and len(receipt["confirmations"]) >= 2
            and all(r["passed"] for r in receipt["confirmations"]),
            "uncertified solution",
        )
    else:
        decision = row["methods"]["adaptive"]
        require(decision["novel"] and decision["accepted"], "no new answer recorded")
        entry = row["probes"][decision["answer"]]
        expected = {"solution": (entry["tree"], entry["patch"])}
        gate = row["gates"][entry["tree"]]
        require(gate["passed"] and gate["repeat"]["passed"], "missing independent confirmation")
        failed = {k for k, v in row["gates"].items() if not v["passed"]}
        failed.discard(row["base"])
    return row, expected, failed


def donors_for(data, pins, row, base, root):
    donors = {}
    for name, submission in row["pool"].items():
        if "tree" not in submission:
            continue
        hashes = pins["submissions"][name]
        labels = verified(data / "result" / (name + ".json"), hashes["result"])
        require(row["instance"] not in json.loads(labels)["resolved"], "reported success")
        raw = verified(data / "pred" / (name + ".jsonl"), hashes["pred"])
        entries = (json.loads(line) for line in raw.split(b"\n") if line.strip())
        (item,) = (record for record in entries if record["instance_id"] == row["instance"])
        delta = item["model_patch"].encode()
        require(sha(delta) == submission["sha256"], "wrong submission")
        put(root, base)
        apply(root, delta, base)
        donors[name] = files(root, base)
        require(identity(donors[name]) == submission["tree"], "wrong input tree")
    return donors


def unpack(blob, names, folder=None):
    """Only regular package and test files are needed. Never extract links."""
    base = {}
    with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as archive:
        for member in archive:
            if not member.isfile() or "/" not in member.name:
                continue
            name = member.name.split("/", 1)[1]
            parts = Path(name).parts
            if not parts or parts[0] not in ("django", "sympy", "tests"):
                continue
            if any(
                p in {".git", ".."} or p.endswith(".env") or p.startswith(".env.") for p in parts
            ):
                continue
            if name in names or folder:
                payload = archive.extractfile(member).read()
                if name in names:
                    base[name] = payload
                if folder:
                    # Private empty directory. Entries above are ordinary
                    # files with a permitted root and no parent components.
                    target = folder / name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with target.open("xb") as f:
                        f.write(payload)
    require(set(base) == set(names), "source file absent")
    return base


def upstream(case, meta, data, root, base):
    rows = read(data / "upstream" / f"{case}.files")
    require(
        sha([[f["filename"], f.get("patch")] for f in rows]) == meta["diff"],
        "upstream changes differ",
    )
    edits = {}
    for f in rows:
        name = f["filename"]
        if name in base or ("tests" in Path(name).parts and name.endswith(".py")):
            edits[name] = f"--- a/{name}\n+++ b/{name}\n{f['patch']}\n".encode()
    tests = set(edits) - base.keys()
    require(tests and set(edits) & base.keys(), "missing upstream controls")
    apply(root, b"".join(edits.values()), edits)
    correct = files(root, base)
    put(root, base)
    return correct


def command(root, script, *args, binary=False):
    python = os.environ.get("MOSAIC_BENCH_PYTHON", sys.executable)
    p = subprocess.run(
        [python, "-I", "-B", HERE / script, *args],
        cwd=root,
        capture_output=True,
        env=environment(root),
        timeout=300,
        check=False,
    )
    if binary and p.returncode in (0, 1) and not p.stderr:
        return p.returncode == 0
    if p.returncode:
        raise RuntimeError(p.stderr[-900:].decode(errors="replace"))
    return json.loads(p.stdout)


def gate(case, root, deps, tree):
    if case == "14631":
        return command(root, "forms_retest.py", "--mode", "heldout", root, deps, binary=True)
    result = command(root, "oracle.py", case, root, deps, *tree)
    require(result["executed"] or result["errors"] == ["build"], "empty test suite")
    return result["passed"]


def challenge(case, root, deps):
    if case == "14631":
        report = command(root, "forms_audit.py", "--test", root, deps)
        require(
            report["executed"] == 120
            and not report["skipped"]
            and not report["errors"]
            and not report["failed"],
            "forms suite failed",
        )
        items = report["files"]
        require(len(items) == 4, "incomplete file defaults")
    else:
        items = command(root, "challenge_cases.py", case, root, deps)
        require(
            len(items) == {"14315": 396, "19783": 266}[case]
            and all(item[1] == "value" for item in items),
            "incomplete observations",
        )
    return {"count": len(items), "digest": sha(items)}


def replay(case, data, meta, blob, base, pool, solution, withdrawals):
    """The gate sees real files, in fresh processes, with the upstream test patch."""
    started = time.monotonic()
    deps = data / "deps"
    require(deps.is_dir(), "prepare source dependencies first")
    observations = []
    result = {"inputs": {}, "withdrawals": {}, "confirmations": observations}
    for phase in ("controls", "first", "repeat"):
        with tempfile.TemporaryDirectory(prefix="mosaic-confirm-") as directory:
            root = Path(directory)
            require(unpack(blob, base, root) == base, "base changed")
            reference = upstream(case, meta, data, root, base)

            def check(tree, *, broad=False, root=root):
                put(root, tree)
                verdict = gate(case, root, deps, tree)
                observation = challenge(case, root, deps) if broad and verdict else None
                require(files(root, base) == tree, "a checker wrote source files")
                return verdict, observation

            if phase == "controls":
                require(not check(base)[0], "unchanged base passed")
                ok, expected = check(reference, broad=True)
                require(ok, "positive control failed")
                result["reference"] = expected
                for key, tree in pool.items():
                    passed, _ = check(tree)
                    result["inputs"][key] = passed
                    require(not passed, "an individual input passed")
                for name, tree in withdrawals.items():
                    result["withdrawals"][name] = check(tree)[0]
            else:
                apply(root, export(base, solution), base)
                require(files(root, base) == solution, "exported answer changed")
                ok, observation = check(files(root, base), broad=True)
                require(ok and observation == result["reference"], "confirmation failed")
                observations.append(observation)
            print(case, phase, "verified", file=sys.stderr, flush=True)
    result["elapsed_s"] = time.monotonic() - started
    return result


def verify(case, recipe, data, out=None, execute=False):
    start = time.monotonic()
    pins = read(HERE / "sources.json")
    meta = {**pins["tasks"], **pins["transfer"]}[case]
    blob = verified(data / "upstream" / f"{case}.tar.gz", meta["archive"])
    row, expected, failed = records(case)
    base = unpack(blob, recipe["files"])
    require(identity(base) == row["base"] and row["instance"] == meta["id"], "wrong base")
    programs = recipe["programs"]
    require(programs.keys() == expected.keys(), "wrong set of reconstructions")
    with tempfile.TemporaryDirectory(prefix="mosaic-git-") as tmp:
        root = Path(tmp)
        donors = donors_for(data, pins, row, base, root)
        proposals = {}
        for name, program in programs.items():
            answer = reconstruct(base, donors, program)
            delta = export(base, answer)
            require((identity(answer), sha(delta)) == expected[name], "published bytes differ")
            put(root, base)
            apply(root, delta, base)
            require(files(root, base) == answer, "Git replay mismatch")
            proposals[name] = answer
            if out:
                with (out / f"{case}-{name}.patch").open("xb") as f:
                    f.write(delta)
    pool = {identity(t): t for t in donors.values()}
    if "first" in proposals:
        pool[identity(proposals["first"])] = proposals["first"]
    require(set(pool) == failed, "failed input receipts differ from reconstructed pool")
    key, patch_key = expected["solution"]
    require(key not in pool and key != identity(base), "answer already available")
    program = programs["solution"]
    sources = {part["donor"] for op in program for part in (op, op.get("undo")) if part}
    withdrawals = {name: reconstruct(base, donors, program, name) for name in sorted(sources)}
    require(
        len(sources) > 1 and all(identity(t) != key for t in withdrawals.values()),
        "vacuous contribution",
    )
    result = {
        "instance": row["instance"],
        "submissions": len(donors),
        "verified_input_trees": len(pool),
        "base": identity(base),
        "solution": key,
        "patch": patch_key,
        "withdrawals": {k: identity(v) for k, v in withdrawals.items()},
        "reconstruction_s": time.monotonic() - start,
    }
    if execute:
        result["replay"] = replay(
            case, data, meta, blob, base, pool, proposals["solution"], withdrawals
        )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--data", type=Path, default=HERE.parent / "work")
    parser.add_argument("--out", type=Path, help="new directory for the reconstructed patches")
    parser.add_argument(
        "--execute", action="store_true", help="also execute the independent checks"
    )
    opts = parser.parse_args()
    recipes = read(HERE / "recipes.json")
    cases = opts.cases or list(recipes)
    if not set(cases) <= recipes.keys() or len(set(cases)) != len(cases):
        parser.error("expected unique case numbers from recipes.json")
    if opts.out:
        opts.out.mkdir(parents=True)
    for case in cases:
        report = verify(case, recipes[case], opts.data.resolve(), opts.out, opts.execute)
        print(json.dumps(report, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
