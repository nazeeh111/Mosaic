"""Execute reviewed file fragments. Run search and grading in separate stages."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from mosaic.edits import Space
from mosaic.engine import solve
from mosaic.fragments import overlays
from mosaic.workspace import digest, git

from .evidence import read, require
from .fragment_screen import CASES, EXECUTABLE, OUT, check_blob, elapsed, files, now
from .study import atomic, patch

HERE = Path(__file__).resolve().parent
METHODS = (
    "selection",
    "prior",
    "files",
    "unranked",
    "integrated",
    "paired",
    "additive",
    "greedy",
    "evolve",
    "random",
)
PROBES = dict(
    zip(EXECUTABLE, [("names", 6), ("data", 6), ("nested", 3), ("chars", 5)], strict=True)
)
LIMIT = 8


def invoke(root, args):
    env = {"PATH": os.environ["PATH"], "LANG": "en_US.UTF-8", "HOME": str(root), "TZ": "UTC"}
    return subprocess.run(args, cwd=root, env=env, timeout=720, check=False, capture_output=True)


def control_patch(folder, case, base):
    """Keep only the control-specific files exercised by these fixtures."""
    raw = (folder / "tasks" / case / "gold.patch").read_bytes()
    keep = set(base) | {"lib/jekyll/data_entry.rb", "lib/jekyll/data_hash.rb"}
    changes = {}
    for diff in re.split(rb"(?=^diff --git )", raw, flags=re.MULTILINE):
        if not diff:
            continue
        name = diff.splitlines()[0].split(b" b/")[1].decode()
        if name in keep:
            changes[name] = diff
    require(changes, "no applicable positive control")
    return changes


def execute(root, case, kind, phase):
    mode = "probe" if phase == "public" else "gate"
    ruby = case.startswith("jekyll")
    name = "check.rb" if ruby else "check.cpp"
    fixture = HERE / "fixtures" / f"fragment_{kind}.{name.split('.')[-1]}"
    shutil.copyfile(fixture, root / name)
    build = None
    if ruby:
        cmd = ["ruby", "--disable-gems", name]
    else:
        proc = invoke(
            root,
            ["c++", "-std=c++17", "-O0", "-DFMT_HEADER_ONLY", "-Iinclude", name, "-o", "check"],
        )
        build = digest(proc.stderr)
        if proc.returncode:
            if (
                proc.returncode != 1
                or b"error:" not in proc.stderr
                or b"include/fmt/" not in proc.stderr
            ):
                raise ValueError(
                    "unexplained compiler failure: " + proc.stderr[-500:].decode(errors="replace")
                )
            return {"status": "compile", "build": build, "bits": 0}
        cmd = ["./check"]
    result = invoke(
        root, [*cmd, mode, *(["upstream"] if mode == "probe" and kind == "chars" else [])]
    )
    if result.returncode:
        # An unknown setup or crash must never establish an agent failure.
        raise ValueError("fixture failure: " + result.stderr[-700:].decode(errors="replace"))
    item = {"status": "ran", "output": digest(result.stdout), "build": build}
    if mode == "probe":
        values = json.loads(result.stdout)
        require(
            len(values) == PROBES[case][1] and all(type(b) is bool for b in values),
            "check protocol",
        )
        item["bits"] = sum(1 << i for i, v in enumerate(values) if v)
    else:
        require(result.stdout.strip(), "empty independent result")
    return item


class Replay:
    def __init__(self, folder, case):
        self.folder = folder
        self.out = folder / "study" / case
        self.out.mkdir(parents=True, exist_ok=True)
        self.case = case
        self.kind, n = PROBES[case]
        self.names = list(map(str, range(n)))
        self.target = (1 << n) - 1
        self.base = files(folder, case)
        self.support = files(folder, case, support=True, gate=True)
        self.control = control_patch(folder, case, self.base)
        self.capture = read(folder / "screen.json")[case]
        sources = read(folder / "review" / case / "sources.json")
        self.inputs = sources["originals"]
        self.parts = sources["fragments"]
        require([digest(t) for t in self.inputs] == self.capture["inputs"], "originals changed")
        require(
            [digest(t) for t in self.parts]
            == list(dict.fromkeys(e["tree"] for e in self.capture["events"])),
            "observations changed",
        )
        self.trees = {digest(t): t for t in [self.base, *self.inputs]}
        relevant = [
            Path(__file__),
            CASES,
            HERE / "study.py",
            HERE / "fragment_screen.py",
            *sorted((HERE / "fixtures").glob("fragment_*")),
            *sorted((HERE.parent / "mosaic").glob("*.py")),
        ]
        pins = {p.name: digest(p.read_bytes()) for p in relevant}
        pins["screen"] = digest(self.capture)
        tool = "ruby" if case.startswith("jekyll") else "c++"
        self.runtime = invoke(folder.resolve(), [tool, "--version"]).stdout.decode().splitlines()[0]
        self.pin = digest([pins, self.runtime, case])
        manifest = self.out / "pin.json"
        if manifest.exists():
            require(read(manifest)["id"] == self.pin, "changed inputs or runtime on resume")
        else:
            atomic(manifest, {"id": self.pin, "files": pins, "runtime": self.runtime})

    def measure(self, phase, tree=None):
        key = digest(tree) if tree is not None else "reference"
        path = self.out / (phase + "-" + key + ".json")
        if path.exists():
            record = read(path)
            signature = record.pop("signature")
            require(
                digest(record) == signature
                and record["tree"] == key
                and record["pin"] == self.pin
                and record["phase"] == phase,
                "mismatched saved observation",
            )
            return record
        start = now()
        with tempfile.TemporaryDirectory(prefix="mosaic-files-") as temp:
            root = Path(temp)
            for p, value in (self.base | self.support).items():
                dest = root / p
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(value.encode())
            if tree is None:
                for name, raw in self.control.items():
                    git(root, "apply", "--no-index", "--whitespace=nowarn", "-", data=raw)
                    oid = re.search(rb"^index [a-f0-9]+\.\.([a-f0-9]+)", raw, re.MULTILINE)[1]
                    check_blob((root / name).read_bytes().decode(), oid.decode())
                change = b"".join(self.control.values())
            else:
                change = patch(self.base, tree)
                if change:
                    git(root, "apply", "--no-index", "--whitespace=nowarn", "-", data=change)
                require(
                    all((root / p).read_bytes() == v.encode() for p, v in tree.items()),
                    "Git replay mismatch",
                )
            before = {
                str(p.relative_to(root)): digest(p.read_bytes())
                for p in root.rglob("*")
                if p.is_file()
            }
            try:
                record = execute(root, self.case, self.kind, phase)
            except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
                record = {"status": "unknown", "bits": None, "diagnostic": digest(str(exc))}
                print(self.case, phase, key, "unknown", str(exc)[:250], flush=True)
            require(
                all(digest((root / p).read_bytes()) == v for p, v in before.items()),
                "source changed during test",
            )
        record.update(phase=phase, tree=key, pin=self.pin, patch=digest(change), **elapsed(start))
        atomic(path, {**record, "signature": digest(record)})
        print(self.case, phase, key[:12], record["status"], record.get("bits"), flush=True)
        return record

    def run(self, method, observed):
        start = now()
        timing = {"wall": 0, "cpu": 0}
        history = []

        def check(tree, role):
            before = now()
            k = digest(tree)
            self.trees[k] = tree
            if k not in observed:
                observed[k] = self.measure("public", tree)
            row = observed[k]
            history.append([role, k])
            for metric, delta in elapsed(before).items():
                timing[metric] += delta
            return {"passed": row["bits"]}

        space = Space(
            self.base, self.inputs, fragments=[] if method in {"selection", "prior"} else self.parts
        )
        algorithm = "adaptive" if method in METHODS[:5] else method
        if method == "unranked":
            # Retain every edit and conflict. Disable only the overlay priority.
            space.fragments = []
        result = solve(
            space,
            self.names,
            check,
            seed=378,
            method=algorithm,
            budget=0 if method in {"files", "selection"} else LIMIT,
        )
        answer = result["winner"]
        if method == "files" and answer is None:
            rows = {r["mask"]: r["passed"] for r in result["trace"] if r["passed"] is not None}
            for mask, _ in overlays(space, rows):
                if check(space.render(mask), "search")["passed"] == self.target:
                    answer = mask
                    break
                if sum(role == "search" for role, _ in history) >= LIMIT:
                    break
        key = None if answer is None else digest(space.render(answer))
        hits = sum(r == "search" for r, _ in history)
        require(
            hits <= LIMIT and len(history) == len({k for _, k in history}),
            "duplicate or excess charges",
        )
        return {
            "answer": key,
            "first": hits if key else None,
            "trace": history,
            "plan": {k: v - timing[k] for k, v in elapsed(start).items()},
        }

    def search(self):
        path = self.out / "sealed.json"
        require(not path.exists(), "already sealed")
        observed = {}
        require(self.measure("public")["bits"] == self.target, "bad public control")
        methods = {m: self.run(m, observed) for m in METHODS}
        require(
            observed[digest(self.base)]["bits"] not in (None, self.target),
            "broken negative control",
        )
        public = {
            "case": self.case,
            "pin": self.pin,
            "runtime": self.runtime,
            "methods": methods,
            "public": observed,
            "control": self.measure("public"),
            "base": digest(self.base),
        }
        for k in {d["answer"] for d in methods.values()} - {None}:
            atomic(self.out / (k + ".answer.json"), self.trees[k])
        atomic(path, {"digest": digest(public), "search": public})
        print(self.case, "sealed", digest(public), flush=True)

    def grade(self):
        path = self.out / "graded.json"
        require(not path.exists(), "already graded")
        sealed = read(self.out / "sealed.json")
        row = sealed["search"]
        require(digest(row) == sealed["digest"] and row["pin"] == self.pin, "search changed")
        targets = sorted({v["answer"] for v in row["methods"].values()} - {None})
        expected = self.measure("gate")
        require(expected["status"] == "ran", "broken reference")
        inputs = {k: self.measure("gate", tree) for k, tree in self.trees.items()}
        require(
            inputs[row["base"]]["status"] == "ran"
            and inputs[row["base"]]["output"] != expected["output"],
            "ineffective independent test",
        )
        checks = {}
        for k in targets:
            tree = read(self.out / (k + ".answer.json"))
            require(digest(tree) == k, "changed proposal")
            checks[k] = [self.measure(phase, tree) for phase in ("confirm1", "confirm2")]
        atomic(path, {**sealed, "reference": expected, "inputs": inputs, "checks": checks})
        print(self.case, "graded", len(targets), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["search", "grade"])
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--case", choices=EXECUTABLE)
    args = parser.parse_args()
    for case in [args.case] if args.case else EXECUTABLE:
        replay = Replay(args.out, case)
        if args.stage == "search":
            replay.search()
        else:
            replay.grade()
