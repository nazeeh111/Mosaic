"""Pinned support sources for offline PHP episode replay."""

from __future__ import annotations

import json
import os
import re
import tarfile
import tempfile
import time
from pathlib import Path

from mosaic.workspace import digest

from .languages import FIXTURES, ROOT, config, exe, launch
from .sources import DATA, apply, source

LOCK = FIXTURES.with_name("php-input.json")
CACHE = DATA / "native-tools"
CARBON = "briannesbitt__carbon-3005"
CASES = {
    CARBON: (["zero", "one", "negative", "mixed", "construct"], 60),
    "php-cs-fixer__php-cs-fixer-7663": (["while", "if", "for", "keep", "insert"], 22),
    "php-cs-fixer__php-cs-fixer-7875": (["two", "three", "simple", "keep", "insert"], 46),
}


def fetch(case):
    pin = json.loads(LOCK.read_bytes())
    entry = pin["tasks"][case]
    checkout = config()[case]
    source(
        f"https://codeload.github.com/{checkout['repo']}/tar.gz/{checkout['base']}",
        entry["base"],
        CACHE / case / "base.tar.gz",
    )
    if case == CARBON:
        for repo, dep in pin["dependencies"].items():
            source(
                f"https://codeload.github.com/{repo}/tar.gz/refs/tags/{dep['ref']}",
                dep["sha256"],
                CACHE / (repo.replace("/", "_") + ".tar.gz"),
            )
    else:
        source(
            "https://github.com/PHP-CS-Fixer/PHP-CS-Fixer/releases/download/"
            f"{entry['release']}/php-cs-fixer.phar",
            entry["phar"],
            CACHE / entry["file"],
        )


def unpack(archive, folder, project=False):
    with tarfile.open(archive) as tar:
        for part in tar:
            rel = Path(*Path(part.name).parts[1:])
            if not part.isfile() or ".." in rel.parts or rel.is_absolute():
                continue
            if str(rel) not in {"composer.json", "Resources/data/parents.json"} and (
                rel.suffix != ".php" or (project and rel.parts[0] not in {"src", "lazy"})
            ):
                continue
            path = folder / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as dst:
                dst.write(tar.extractfile(part).read())


def prepare(case, folder):
    """A fresh import root per issue. Carbon's fix involves several PHP files."""
    pin = json.loads(LOCK.read_bytes())
    entry = pin["tasks"][case]
    fetch(case)
    program = Path(exe(os.environ.get("MOSAIC_PHP", "php"))).resolve()
    cmd = [program]
    if "frankenphp" in program.name:
        if (
            program.name == pin["runner"]["file"]
            and digest(program.read_bytes()) != pin["runner"]["sha256"]
        ):
            raise ValueError("runner fingerprint changed")
        cmd.append("php-cli")
    cmd.append("-n")
    # Reflection canonicalizes /var to /private/var on macOS.
    folder = folder.resolve()
    regular = folder / "base"
    reference = folder / "reference" if case == CARBON else regular
    for root in dict.fromkeys((regular, reference)):
        unpack(CACHE / case / "base.tar.gz", root / case, project=True)
        (root / LOCK.name).write_bytes(LOCK.read_bytes())
        if case != CARBON:
            (root / entry["file"]).write_bytes((CACHE / entry["file"]).read_bytes())
            continue
        for repo in pin["dependencies"]:
            sub = repo.replace("/", "_")
            unpack(CACHE / (sub + ".tar.gz"), root / sub)
    if case == CARBON:
        # Include all PHP implementation files of the upstream solution,
        # even though the archived attempts change only CarbonInterval.
        delta = (ROOT / "tasks" / case / "gold.patch").read_bytes().decode()
        delta = delta[delta.index("diff --git a/src/") :]
        names = re.findall(r"^\+\+\+ b/(src/.*\.php)$", delta, flags=re.MULTILINE)
        original = {n: (reference / case / n).read_bytes().decode() for n in names}
        for name, text in apply(original, delta).items():
            (reference / case / name).write_bytes(text.encode())
    return cmd, regular, reference


def trial(case, data, mode, runtime):
    names, n = CASES[case]
    cmd, regular, reference = runtime
    root = reference if mode.startswith("ref-") else regular
    mode = mode.removeprefix("ref-")
    start = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="mosaic-php-") as tmp:
        path = Path(tmp) / "Version.php"
        path.write_bytes(data)
        run = launch(tmp, *cmd, FIXTURES / "replay.php", root, case, path, mode)
        duration = time.monotonic() - start
        if path.read_bytes() != data:
            raise ValueError("source changed")
        if run.returncode == 7:
            return {
                "status": "build",
                "values": [False] * len(names) if mode == "probe" else [],
                "wall": duration,
            }
        if run.returncode:
            raise ValueError((run.stdout + run.stderr)[-800:])
        # One abandoned edit prints a tokenizer trace. Score the returned
        # strings in the fixture and report side effects separately.
        debug, _, output = run.stdout.rstrip().rpartition(b"\n")
        values = json.loads(output)
        if not isinstance(values, list) or len(values) != (len(names) if mode == "probe" else n):
            raise ValueError("unexpected PHP response")
        if mode == "probe" and any(type(v) is not bool for v in values):
            raise ValueError("invalid check")
        return {"status": "ok", "values": values, "wall": duration, "stdout_bytes": len(debug)}
