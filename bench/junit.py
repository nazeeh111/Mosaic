"""Run Gson's complete JsonPrimitiveTest with its upstream regression patch applied."""

from __future__ import annotations

import json
import os
import re
import subprocess
import tarfile
import tempfile
import time
from pathlib import Path

from mosaic.workspace import digest

from .cross_language import load
from .languages import GSON, ROOT, compile_gson, exe, launch
from .multilingual import LOCK, PUBLIC
from .sources import DATA, apply, source
from .study import atomic

TEST = "gson/src/test/java/com/google/gson/JsonPrimitiveTest.java"
HELPER = "gson/src/test/java/com/google/gson/common/MoreAsserts.java"
TYPE = "com.google.gson.JsonPrimitiveTest"


def support():
    pin = json.loads(Path(__file__).with_suffix(".json").read_bytes())
    locations = []
    for name, sha in pin["jars"].items():
        location = DATA / "jdeps" / Path(name).name
        source(f"{PUBLIC}/bazelbuild/bazel/{pin['revision']}/third_party/{name}", sha, location)
        locations.append(location)
    task = json.loads(LOCK.read_bytes())["task_repo"]
    files = {}
    for name, sha in pin["files"].items():
        rel = f"tasks/{GSON}/{name}"
        files[name] = source(
            f"{PUBLIC}/SWE-bench/swe-bench-multilingual-tasks/{task}/{rel}", sha, ROOT / rel
        )
    return locations, json.loads(files["tests.json"]), files["test.patch"]


def compile_java(folder, sources, libraries):
    args = [
        "-proc:none",
        "-encoding",
        "UTF-8",
        "-d",
        folder,
        "-cp",
        os.pathsep.join(map(str, libraries)),
    ]
    result = launch(folder, exe("javac"), *args, *sources)
    if result.returncode:
        raise ValueError(result.stderr[-1200:])


def execute(tree, support_path):
    started = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="mosaic-junit-") as tmp:
        root = Path(tmp)
        path = root / "JsonPrimitive.java"
        (code,) = tree.values()
        path.write_bytes(code.encode())
        compile_java(root, [path], support_path)
        classpath = os.pathsep.join(map(str, [root, *support_path]))
        proc = launch(root, exe("java"), "-cp", classpath, "org.junit.runner.JUnitCore", TYPE)
        stdout = proc.stdout.decode()
        if proc.returncode == 0 and (match := re.search(r"OK \((\d+) tests\)", stdout)):
            count = int(match[1])
            failed = []
        elif proc.returncode == 1 and (
            match := re.search(r"Tests run: (\d+),  Failures: (\d+)", stdout)
        ):
            count = int(match[1])
            failed = re.findall(
                r"(?m)^\d+\) (test\w+)\(com.google.gson.JsonPrimitiveTest\)", stdout
            )
            if len(failed) != int(match[2]):
                raise ValueError("unexpected JUnit failure type")
        else:
            raise ValueError((proc.returncode, stdout[-700:], proc.stderr[-600:]))
        if count != 26 or path.read_bytes() != code.encode():
            raise ValueError("unexpected test count or edited source")
        return {
            "tree": digest(tree),
            "tests": count,
            "failed": failed,
            "command_s": time.perf_counter() - started,
        }


def main():
    started = time.perf_counter()
    libraries, tests, delta = support()
    base, originals, upstream, episode = load(GSON)
    (winner,) = set(originals) - {episode["terminal"]}
    versions = {
        "base": base,
        "upstream": upstream,
        "terminal": originals[episode["terminal"]],
        "earlier": originals[winner],
        "earlier_repeat": originals[winner],
    }
    with tempfile.TemporaryDirectory(prefix="mosaic-library-") as tmp:
        root = Path(tmp)
        classes = compile_gson(root)
        with tarfile.open(ROOT / "gson.tar.gz") as tar:
            content = {
                item.name.split("/", 1)[-1]: tar.extractfile(item).read().decode()
                for item in tar
                if item.name.split("/", 1)[-1] in (TEST, HELPER)
            }
        patched = apply(content, delta.decode())
        tests_dir = root / "suite"
        tests_dir.mkdir()
        for name, text in patched.items():
            (tests_dir / Path(name).name).write_bytes(text.encode())
        compile_java(tests_dir, sorted(tests_dir.glob("*.java")), [classes, *libraries])
        results = {}
        for name, version in versions.items():
            row = execute(version, [tests_dir, classes, *libraries])
            results[name] = row
            print(name, row, flush=True)
    expected = [test.split("#")[-1] for test in tests["FAIL_TO_PASS"]]
    if sorted(results["base"]["failed"]) != sorted(expected) or results["upstream"]["failed"]:
        raise ValueError("unreliable control")
    record = {
        "instance": GSON,
        "tests_source": digest(patched),
        "test_ids": tests,
        "javac": subprocess.check_output([exe("javac"), "-version"], text=True).strip(),
        "reported_usd": episode["reported_usd"],
        "calls": episode["calls"],
        "observed_span_s": episode["observed_span_s"],
        "recovery_model_calls": 0,
        "wall_s": time.perf_counter() - started,
        "versions": results,
    }
    atomic(ROOT / "junit.json", record)


if __name__ == "__main__":
    main()
