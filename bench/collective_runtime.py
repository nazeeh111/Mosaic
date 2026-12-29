"""One private CPython WASI build per invocation. No precompiled input accepted."""

from __future__ import annotations

import io
import json
import resource
import selectors
import shutil
import subprocess
import tempfile
import time
import zipfile
from contextlib import contextmanager
from pathlib import Path

from .collective_data import BUILTINS
from .evidence import require, sha

# The largest public arithmetic programs exhaust a 50-billion-instruction
# allowance before the comparison finishes. Bound the session and each reply.
FUEL = 50_000_000_000_000
LIMITS = ["-C", "cache=n", "-W", f"fuel={FUEL}", "-W", "max-memory-size=134217728"]


def clock():
    children = resource.getrusage(resource.RUSAGE_CHILDREN)
    return time.perf_counter(), time.process_time() + children.ru_utime + children.ru_stime


def spent(start):
    return {
        name: round(stop - begin, 6)
        for name, stop, begin in zip(("wall", "cpu"), clock(), start, strict=True)
    }


@contextmanager
def build(blob):
    binary = shutil.which("wasmtime")
    if not binary:
        raise ValueError("put a trusted Wasmtime executable on PATH")
    binary = str(Path(binary).resolve())
    with tempfile.TemporaryDirectory(prefix="mosaic-guest-") as folder:
        root = Path(folder)
        lib = root / "guest/lib/python314.zip"
        lib.parent.mkdir(parents=True)
        with zipfile.ZipFile(io.BytesIO(blob)) as source, zipfile.ZipFile(lib, "w") as dest:
            module = source.read("python.wasm")
            require(
                sha(module) == "d24bd98d3071af6b17d51d53a08700b9acef59172a0afcb6adb733645c2a1715",
                "Python module",
            )
            (root / "python.wasm").write_bytes(module)
            for path in sorted(source.namelist()):
                if path.startswith("lib/python3.14/") and path.endswith(".py"):
                    name = path.removeprefix("lib/python3.14/")
                    info = zipfile.ZipInfo(name)
                    info.external_attr = 0o444 << 16
                    dest.writestr(info, source.read(path))
        # Nothing outside this temporary directory can supply the compiled image.
        subprocess.run(
            [binary, "compile", *LIMITS, "-o", "python.cwasm", "python.wasm"],
            cwd=root,
            check=True,
            env={"RAYON_NUM_THREADS": "3"},
            timeout=600,
        )
        version = subprocess.check_output([binary, "--version"], env={}, text=True).strip()
        yield Runtime(root, binary, version, lib)


class Runtime:
    def __init__(self, root, binary, version, lib):
        self.root = root
        self.binary = binary
        self.version = version
        self.lib = lib
        self.identity = sha(lib.read_bytes())

    @contextmanager
    def session(self, script="collective_guest.py"):
        code = Path(__file__).with_name(script).read_text()
        args = [
            self.binary,
            "run",
            *LIMITS,
            "-S",
            "tcp=n,udp=n,allow-ip-name-lookup=n,inherit-env=n",
            "--allow-precompiled",
            "--dir",
            "guest::/",
            "python.cwasm",
            "-I",
            "-S",
            "-B",
            "-c",
            code,
        ]
        with (
            tempfile.TemporaryFile() as log,
            subprocess.Popen(
                args,
                env={},
                cwd=self.root,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=log,
            ) as proc,
            selectors.DefaultSelector() as waiter,
        ):
            waiter.register(proc.stdout, selectors.EVENT_READ)

            def request(data):
                proc.stdin.write(json.dumps(data).encode() + b"\n")
                proc.stdin.flush()
                if not waiter.select(1800):
                    raise TimeoutError("guest reply")
                line = proc.stdout.readline(4096)
                if not line.endswith(b"\n"):
                    raise ValueError("absent or oversized guest reply")
                return json.loads(line)

            def setup(case, field="public"):
                inputs = case[field]
                n = request([case["fn"], inputs, case["reference"], BUILTINS])
                require(n == len(inputs), "guest contract")

            try:
                yield setup, request
                proc.stdin.close()
                require(proc.wait(timeout=30) == 0, "WASI status")
                require(sha(self.lib.read_bytes()) == self.identity, "changed guest library")
            except Exception as error:
                if proc.poll() is None:
                    proc.kill()
                proc.wait()
                log.seek(0)
                error.add_note(log.read(4000).decode(errors="replace"))
                raise
