"""Small executable boundaries for the Java and Ruby archive cases."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tarfile
import tempfile
import time
from pathlib import Path

from .sources import DATA, source

CASES = {
    "fluent__fluentd-3641": ["ipv6", "loopback", "hostname", "ipv4"],
    "google__gson-2311": ["different", "reverse", "negative", "same", "mixed", "float", "nan"],
    "jekyll__jekyll-9141": ["relative", "repeat", "conflict", "separate", "single"],
    "rubocop__rubocop-13560": ["argument", "literal", "unix", "unrelated", "array", "pair"],
}

GSON = "google__gson-2311"
GSON_SHA = "59e8da3f5ca0794840b04b72377a9bf2ffdcf55361baef65d937faeeb515fa29"
FIXTURES = Path(__file__).resolve().with_name("fixtures")
ROOT = DATA / "sept2"


def config():
    return json.loads(FIXTURES.with_name("multilingual.json").read_bytes())["inputs"]


def exe(tool):
    path = shutil.which(tool)
    if not path:
        raise ValueError(f"missing executable: {tool}")
    return path


def launch(cwd, *cmd):
    env = {"PATH": os.environ["PATH"], "LANG": "C", "HOME": str(cwd), "TZ": "UTC"}
    return subprocess.run(cmd, cwd=cwd, env=env, timeout=300, check=False, capture_output=True)


def compile_gson(folder):
    pin = config()[GSON]
    archive = ROOT / "gson.tar.gz"
    source(f"https://codeload.github.com/google/gson/tar.gz/{pin['base']}", GSON_SHA, archive)
    classes = folder / "classes"
    classes.mkdir(parents=True)
    files = []
    with tarfile.open(archive) as tar:
        for member in tar:
            rel = Path(*Path(member.name).parts[1:])
            if not member.isfile() or ".." in rel.parts or rel.suffix != ".java":
                continue
            if not any(
                rel.is_relative_to("gson/src/main/" + name + "/com")
                for name in ("java", "java-templates")
            ):
                continue
            path = folder / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(tar.extractfile(member).read())
            files.append(path)
    build = launch(
        folder,
        exe("javac"),
        "-proc:none",
        "-encoding",
        "UTF-8",
        "-d",
        classes,
        *files,
        FIXTURES / "Numbers.java",
    )
    if build.returncode:
        raise ValueError(build.stderr[-1200:])
    return classes


def trial(case, data, mode, classes):
    """Run one candidate file in a clean directory and a fresh interpreter or JVM."""
    names = CASES[case]
    start = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="mosaic-lang-") as tmp:
        root = Path(tmp)
        java = case == GSON
        path = root / ("JsonPrimitive.java" if java else "version.rb")
        path.write_bytes(data)
        if java:
            build = launch(
                root,
                exe("javac"),
                "-proc:none",
                "-encoding",
                "UTF-8",
                "-cp",
                classes,
                "-d",
                root,
                path,
            )
            args = (exe("java"), "-cp", os.pathsep.join((str(root), str(classes))), "Numbers", mode)
        else:
            build = launch(root, exe("ruby"), "--disable-gems", "-c", path)
            args = (
                exe("ruby"),
                "--disable-gems",
                FIXTURES / "behaviors.rb",
                case.partition("__")[0],
                path,
                mode,
            )
        if build.returncode:
            if build.returncode != 1 or path.name.encode() not in build.stderr:
                raise ValueError(build.stderr[-800:])
            return {
                "status": "build",
                "values": [False] * len(names) if mode == "probe" else [],
                "wall": time.monotonic() - start,
            }
        result = launch(root, *args)
        if result.returncode:
            raise ValueError(result.stderr[-1000:])
        values = json.loads(result.stdout)
        if path.read_bytes() != data:
            raise ValueError("source changed")
        if mode == "probe" and (
            len(values) != len(names) or any(type(v) is not bool for v in values)
        ):
            raise ValueError("invalid probe")
        if mode == "gate" and not values:
            raise ValueError("empty observations")
        return {"status": "ok", "values": values, "wall": time.monotonic() - start}


if __name__ == "__main__":
    # Base-only smoke test, before candidate inspection.
    with tempfile.TemporaryDirectory(prefix="mosaic-java-") as tmp:
        classes = compile_gson(Path(tmp))
        for key in CASES:
            (file,) = config()[key]["files"]
            data = (ROOT / "files" / key / file).read_bytes()
            print(
                key,
                trial(key, data, "probe", classes),
                len(trial(key, data, "gate", classes)["values"]),
                flush=True,
            )
