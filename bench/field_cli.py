"""Exercise the installed CLI on reproducible worker branches and upstream tests."""

from __future__ import annotations

import argparse
import itertools
import json
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

from mosaic.workspace import digest, git

from .distance_study import generate
from .evidence import read, require
from .fragment_screen import elapsed, now
from .kernels import Kernel
from .sources import DATA, source
from .study import atomic

CASES = {
    "batches": (
        "more-itertools/more-itertools",
        "1681cea3cd8fd1bfce41ac5db3987ae919d51b84",
        "1e38ee9ee1a803a1c49ae8a0ce887dc12fe27bee2c0db4af84ba414b89232c1b",
        "more_itertools/more.py",
        "more_itertools.more",
        "tests/test_more.py::ChunkedEvenTests",
        8,
        27815,
    ),
    "size": (
        "python-humanize/humanize",
        "2968d44280a68f775db73ddeb2f2fc6c05edac84",
        "052fb94fa1a4417a529f65185c670131df0ab3b95f5eea814d94caaba67389ba",
        "src/humanize/filesize.py",
        "humanize.filesize",
        "tests/test_filesize.py",
        70,
        27819,
    ),
    "easter": (
        "dateutil/dateutil",
        "1ae807774053c071acc9e7d3d27778fba0a7773e",
        "3abcb788e8281b2b3d3fc6aaf4b08e089ae852ceadf5a2b1056022d4a8436785",
        "src/dateutil/easter.py",
        "dateutil.easter",
        "tests/test_easter.py",
        163,
        27805,
    ),
}
HERE = Path(__file__).resolve().parent
FIXTURE = HERE / "fixtures/field_checks.py"
ARMS = ("distance", "adaptive", "additive")
COMMIT = ("-c", "user.name=Example", "-c", "user.email=example@localhost", "commit", "-qam")


def fetch(folder, name):
    repo, rev, sha, path, _, test, _, _ = CASES[name]
    url = f"https://codeload.github.com/{repo}/tar.gz/{rev}"
    source(url, sha, folder / (name + ".tar.gz"))
    out = folder / name / "repo"
    out.mkdir(parents=True, exist_ok=False)
    with tarfile.open(folder / (name + ".tar.gz")) as archive:
        for member in archive:
            rel = Path(*Path(member.name).parts[1:])
            if not member.isfile() or rel.suffix != ".py" or ".." in rel.parts or rel.is_absolute():
                continue
            if rel.parent == Path(path).parent or str(rel) == test.split("::")[0]:
                dest = out / rel
                dest.parent.mkdir(exist_ok=True, parents=True)
                with dest.open("xb") as f:
                    f.write(archive.extractfile(member).read())
    if name == "size":
        # The build normally generates this version-only module.
        (out / "src/humanize/_version.py").write_text('__version__ = "4.12.3"\n')
    manifest = {str(p.relative_to(out)): digest(p.read_bytes()) for p in out.rglob("*.py")}
    atomic(out.parent / "sources.json", manifest)
    print("Inspect", out, "before creating branches.", flush=True)


def prepare(folder, name, python):
    root = folder / name
    repo = root / "repo"
    origin, revision, _, path, module, test, count, seed = CASES[name]
    require(not (repo / ".git").exists(), "branches already initialized")
    sources = read(root / "sources.json")
    require(
        {str(p.relative_to(repo)): digest(p.read_bytes()) for p in repo.rglob("*.py")} == sources,
        "upstream files changed",
    )
    k = Kernel(name)
    original = (repo / path).read_text()
    require(original.count(k.text) == 1, "unexpected function body")
    shutil.copyfile(FIXTURE, repo / FIXTURE.name)
    for label, rows in [("public", k.public), ("extra", k.private)]:
        data = {
            "name": name,
            "module": module,
            "path": path,
            "method": k.fn,
            "rows": rows,
            "test": test,
            "count": count,
        }
        (repo / (label + ".json")).write_text(json.dumps(data, default=lambda d: d.isoformat()))

    def cmd(stage):
        return [str(python), "-I", "-B", FIXTURE.name, stage]

    start = now()
    for stage in ("plain", "distance", "gate"):
        result = subprocess.run(cmd(stage), cwd=repo, capture_output=True, timeout=300, check=True)
        reply = json.loads(result.stdout)
        require(all(reply.get("checks", reply).values()), "broken positive control")
    calibration = elapsed(start)
    (repo / "results.xml").unlink()
    base, paths, _, generation = generate(k, seed)
    before = now()

    def edit(text):
        (repo / path).write_text(original.replace(k.text, text))

    edit(base)
    git(repo, "init", "-q", "-b", "main")
    git(repo, "add", "--", *sources, "public.json", "extra.json", FIXTURE.name)
    git(repo, *COMMIT, "controlled base")
    branches = {}
    for i, versions in enumerate(paths):
        ref = f"worker-{i}"
        git(repo, "switch", "-qc", ref, "main")
        for j, text in enumerate(versions):
            edit(text)
            git(repo, *COMMIT, f"step {j}", "--allow-empty")
        branches[ref] = git(repo, "rev-parse", "HEAD").decode().strip()
    git(repo, "switch", "-q", "main")
    recorded = elapsed(before)
    support = [p for p in sources if p != path and not p.startswith("tests/")] + [FIXTURE.name]
    common = {
        "version": 1,
        "paths": [path],
        "goal": f"Restore the behavior of {k.fn}",
        "timeout": 300,
    }
    for arm in ["plain", "distance", "gate"]:
        probe = {"argv": cmd(arm), "names": list(map(str, range(48)))}
        files = [*support, "public.json"]
        if arm == "distance":
            probe["distance"] = True
        if arm == "gate":
            files = [*support, "extra.json", test.split("::")[0]]
            probe["names"] = ["differential", "upstream"]
        atomic(root / (arm + ".json"), {**common, "support": files, "probe": probe})
    row = {
        "seed": seed,
        "origin": origin,
        "revision": revision,
        "source": sources[path],
        "base": digest((repo / path).read_bytes()),
        "branches": branches,
        "generation": generation,
        "recording": recorded,
        "calibration": calibration,
        "native_tests": count,
        "fixture": digest(FIXTURE.read_bytes()),
    }
    atomic(root / "prepared.json", row)
    print(name, row, flush=True)


def run(folder, name, exe, method, results):
    root = folder / name
    repo = root / "repo"
    info = read(root / "prepared.json")
    require(digest(FIXTURE.read_bytes()) == info["fixture"], "checker changed")
    require(not git(repo, "status", "--porcelain"), "dirty checkout")
    require(digest((repo / CASES[name][3]).read_bytes()) == info["base"], "different base")
    for ref, sha in info["branches"].items():
        require(git(repo, "rev-parse", ref).decode().strip() == sha, "worker branch changed")
    out = results / name / method
    out.mkdir(parents=True)
    state = out / "state"
    costs = {}

    def call(key, *args, allowed=(0,)):
        start = now()
        p = subprocess.run(
            [str(exe), "--state", str(state), *map(str, args)],
            cwd=repo,
            capture_output=True,
            check=False,
        )
        costs[key] = elapsed(start)
        (out / (key + ".out")).write_bytes(p.stdout)
        (out / (key + ".err")).write_bytes(p.stderr)
        atomic(out / "costs.json", costs)
        require(p.returncode in allowed, f"failed {name} {method} {key}: {p.stderr[-350:]!r}")
        return json.loads(p.stdout)

    task = root / ("distance.json" if method == "distance" else "plain.json")
    call("init", "init", task)
    for ref, sha in info["branches"].items():
        call(ref, "ingest", ref, "--branch", sha, "--usd", "0")
    result = call(
        "recover",
        "recover",
        "--budget",
        "8",
        "--seed",
        info["seed"],
        "--no-reduce",
        "--method",
        "adaptive" if method == "distance" else method,
        allowed=(0, 1),
    )
    path = Path(result["directory"]) / "report.json"
    report = read(path)
    require(call("audit", "audit", path)["decision_replay"], "unverified decisions")
    entry = {
        "case": name,
        "method": method,
        "seed": info["seed"],
        "report": digest(report),
        "status": report["status"],
        "costs": costs,
        "commands": report["cost"]["test_processes"],
        "calls": report["cost"]["recovery_model_calls"],
        "usd": report["cost"]["total_agent_usd"],
        "trace": [[r["mask"], r["passed"]] for r in report["trace"]],
        "history": [[r["run"], r["mask"]] for r in report["snapshots"]],
        "first": report["first_hit"],
        "winner": report["winner"],
    }
    if report["winner"] is not None:
        proof = call("acceptance", "certify", path, "--gate", root / "gate.json", allowed=(0, 1))
        entry["acceptance"] = proof
        entry["cross_run_required"] = report["cross_run_required"]
        entry["donors"] = report["donors"]
        require(proof["report"] == entry["report"], "unrelated gate")
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            rel = CASES[name][3]
            (dest / rel).parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(repo / rel, dest / rel)
            git(
                dest, "apply", "--no-index", "-", data=(path.parent / "solution.patch").read_bytes()
            )
            entry["exact"] = digest((dest / rel).read_bytes()) == info["source"]
        required = report["donors"].values()
        members = sorted(info["branches"])
        entry["minimum_runs"] = next(
            n
            for n in range(1, 5)
            if any(
                all(set(team) & set(v) for v in required)
                for team in itertools.combinations(members, n)
            )
        )
    else:
        card = call("reproduce", "reproduce", path.parent / "next.json")
        entry["missing"] = card["missing"]
        entry["scope"] = card["scope"]
    require(not git(repo, "status", "--porcelain"), "checkout changed")
    atomic(out / "outcome.json", entry)
    print(
        name,
        method,
        entry["status"],
        entry["first"],
        entry.get("exact"),
        entry.get("minimum_runs"),
        flush=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["fetch", "prepare", "run"])
    parser.add_argument("--out", type=Path, default=DATA / "field")
    parser.add_argument("--case", choices=CASES)
    parser.add_argument("--python", type=Path, default=Path(sys.executable))
    parser.add_argument("--exe", type=Path)
    parser.add_argument("--method", choices=ARMS)
    parser.add_argument("--results", type=Path, help="fresh run directory for existing branches")
    args = parser.parse_args()
    folder = args.out.resolve()
    for case in [args.case] if args.case else CASES:
        if args.stage == "fetch":
            fetch(folder, case)
        elif args.stage == "prepare":
            prepare(folder, case, args.python.absolute())
        else:
            if not args.exe:
                parser.error("pass the installed mosaic executable with --exe")
            for method in [args.method] if args.method else ARMS:
                run(folder, case, args.exe.absolute(), method, (args.results or folder).resolve())


if __name__ == "__main__":
    main()
