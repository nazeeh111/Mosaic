"""Prepare a scoped Git repository and test whether all file combinations miss a behavior."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from mosaic.workspace import canonical, digest, git

from .evidence import read, require
from .fragment_replay import control_patch, invoke
from .fragment_screen import OUT, PRICES, check_blob, files, inputs
from .study import atomic

CASE = "jekyll__jekyll-8771"
HERE = Path(__file__).resolve().parent
NAMES = ["rebuild_reader", "skip_nonreader"]
GOAL = (
    "Regenerate a page after a data file it used changes. Keep a page that did not "
    "read the same file unchanged. Both pages must be stable on unchanged builds."
)
COMMAND = ["ruby", "--disable-gems", "reader_gap.rb"]


def prepare(folder):
    repo = folder / "reader-project"
    repo.mkdir()
    base = files(folder, CASE, gate=True)
    path, _ = inputs(CASE)
    for name, text in base.items():
        dest = repo / name
        dest.parent.mkdir(exist_ok=True, parents=True)
        dest.write_bytes(text.encode())
    fixture, sep, _ = (
        (HERE / "fixtures/fragment_data.rb").read_text().partition("\nif ARGV.fetch(0)")
    )
    require(sep, "missing reader fixture")
    (repo / "build_fixture.rb").write_text(fixture)
    shutil.copyfile(HERE / "fixtures/reader_gap.rb", repo / "reader_gap.rb")
    controls = {}
    for key in ["base", "upstream"]:
        with tempfile.TemporaryDirectory(prefix="reader-controls-") as tmp:
            root = Path(tmp) / "control"
            shutil.copytree(repo, root)
            if key == "upstream":
                for name, raw in control_patch(folder, CASE, base).items():
                    git(root, "apply", "--no-index", "--whitespace=nowarn", "-", data=raw)
                    new = raw.split(b"\nindex ", 1)[1].split(b"..", 1)[1].split()[0]
                    check_blob((root / name).read_text(), new.decode())
            p = invoke(root, COMMAND)
            require(not p.returncode and not p.stderr, p.stderr[:400])
            controls[key] = json.loads(p.stdout)
    require(
        controls
        == {
            "base": dict(zip(NAMES, [False, True], strict=True)),
            "upstream": dict.fromkeys(NAMES, True),
        },
        "wrong discrimination",
    )
    git(repo, "init", "-q", "-b", "main")
    git(repo, "add", ".")
    git(repo, "-c", "user.name=Test", "-c", "user.email=test@localhost", "commit", "-qm", CASE)
    task = {
        "version": 1,
        "goal": GOAL,
        "paths": sorted(base),
        "timeout": 90,
        "probe": {"names": NAMES, "argv": COMMAND},
    }
    atomic(folder / "reader-task.json", task)
    agent = read(PRICES)["cases"][CASE]
    state = folder / "reader-state"
    cli = [sys.executable, "-B", "-m", "mosaic", "--state", str(state)]

    def run(*args):
        result = subprocess.run([*cli, *map(str, args)], capture_output=True, check=True)
        return json.loads(result.stdout)

    initialized = run("init", folder / "reader-task.json", "--repo", repo)
    imported = run("ingest", "archive", path, "--fragments", "--usd", str(agent["reported_usd"]))
    require(
        imported["fragments"] == 6 and imported["accepted"] == 2 and not imported["rejected"],
        "changed trace",
    )
    row = {
        "base": digest(base),
        "controls": controls,
        "task": initialized["task"],
        "capture": imported,
    }
    atomic(folder / "reader-ready.json", row)
    print(canonical(row), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUT)
    prepare(parser.parse_args().out.resolve())
