"""Exercise Redis stream commands using a private in-process client and pipes."""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import itertools
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

PATH = "src/t_stream.c"
DRIVER = Path(__file__).with_name("fixtures") / "stream_driver.c"
MAKE = [
    "make",
    "-C",
    "src",
    "-f",
    "Makefile",
    "-f",
    "mosaic.mk",
    "-j2",
    "mosaic-offline",
    "release_hdr=fixture",
    "MALLOC=libc",
    "OPTIMIZATION=-O1",
    "REDIS_CFLAGS=-Wno-error",
]
MK = """mosaic-offline: $(filter-out server.o,$(REDIS_SERVER_OBJ)) mosaic_server.o
\t$(REDIS_LD) -o $@ $^ ../deps/hiredis/libhiredis.a ../deps/lua/src/liblua.a ../deps/hdr_histogram/libhdrhistogram.a ../deps/fpconv/libfpconv.a $(FINAL_LIBS)
"""


def offline(root):
    """Link the fixture into the normal startup path, before any listener starts."""
    src = root / "src"
    header = src / "release.h"
    if not header.exists():
        with header.open("x") as f:
            f.write(
                '#define REDIS_GIT_SHA1 "94b9072e"\n#define REDIS_GIT_DIRTY "1"\n'
                '#define REDIS_BUILD_ID "stream-fixture"\n#include "version.h"\n'
                "#define REDIS_BUILD_ID_RAW REDIS_VERSION REDIS_BUILD_ID REDIS_GIT_DIRTY REDIS_GIT_SHA1\n"
            )
    main = (src / "server.c").read_text()
    start = "int main(int argc, char **argv) {"
    point = "    initListeners();"
    if main.count(start) != 1 or main.count(point) != 1:
        raise ValueError("wrong Redis startup")
    embedded = main.replace(start, DRIVER.read_text() + "\n" + start).replace(
        point, "    return mosaicStreamChecks();"
    )
    for key, data in (("mosaic_server.c", embedded), ("mosaic.mk", MK)):
        path = src / key
        if path.is_symlink() or path.exists() and path.read_text() != data:
            raise ValueError("changed native driver, use a fresh build")
        if not path.exists():
            with path.open("x") as f:
                f.write(data)


NAMES = ["initial", "ordinary", "prefix-hole", "prefix-read", "prefix-lag", "hole", "read", "lag"]


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def environment(home):
    env = {"PATH": os.environ.get("PATH", os.defpath), "HOME": str(home), "LC_ALL": "C"}
    env["GIT_CEILING_DIRECTORIES"] = str(home.resolve())
    if os.getenv("TMPDIR"):
        env["TMPDIR"] = os.environ["TMPDIR"]
    return env


def build(root, source):
    """Relink the reviewed edit. Never reuse a previous program's stream object."""
    import fcntl

    if not (root / "src/Makefile").is_file():
        raise ValueError("expected a private prepared Redis build")
    offline(root)
    lock = root.parent / "replay.lock"
    with lock.open("a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        dest = root / PATH
        expected = (root.parent / "base.sha").read_text().strip()
        original = dest.read_bytes()
        if sha(original) != expected:
            raise ValueError("build source drift, inspect before resuming")
        start = time.monotonic()
        try:
            dest.write_bytes(source)
            for name in ("src/t_stream.o", "src/mosaic-offline"):
                path = root / name
                if path.is_symlink():
                    raise ValueError("unexpected build link")
                path.unlink(missing_ok=True)
            p = subprocess.run(
                MAKE,
                cwd=root,
                env=environment(root.parent),
                capture_output=True,
                check=False,
                timeout=1500,
            )
            if p.returncode:
                raise ValueError("native build failed: " + p.stderr.decode(errors="replace")[-950:])
            exe = root / "src/mosaic-offline"
            if (
                not exe.is_file()
                or source != dest.read_bytes()
                or not (root / "src/t_stream.o").is_file()
            ):
                raise ValueError("incomplete build")
            return exe.read_bytes(), time.monotonic() - start
        finally:
            dest.write_bytes(original)


def reply(reader):
    raw = reader.readline(1000000)
    if not raw.endswith(b"\r\n"):
        raise ValueError("invalid or missing Redis response")
    prefix, payload = raw[:1], raw[1:-2]
    if prefix == b"+":
        return payload.decode()
    if prefix == b":":
        return int(payload)
    if prefix == b"-":
        raise ValueError(payload.decode())
    if prefix in (b"*", b"$"):
        count = int(payload)
        if count == -1:
            return None
        if not 0 <= count <= 100000:
            raise ValueError("unexpected Redis response length")
        if prefix == b"*":
            return [reply(reader) for _ in range(count)]
        data = reader.read(count + 2)
        if len(data) != count + 2 or not data.endswith(b"\r\n"):
            raise ValueError("short bulk reply")
        return data[:-2].decode()
    raise ValueError("bad protocol")


@contextlib.contextmanager
def server(binary):
    """The driver returns before listener initialization. Every command stays local."""
    with tempfile.TemporaryDirectory(prefix="mlag-") as tmp:
        home = Path(tmp).resolve()
        exe = home / "mosaic-offline"
        exe.write_bytes(binary)
        exe.chmod(0o700)
        with (home / "stderr.log").open("wb") as log:
            worker = subprocess.Popen(
                [
                    exe,
                    "--port",
                    "0",
                    "--save",
                    "",
                    "--appendonly",
                    "no",
                    "--daemonize",
                    "no",
                    "--logfile",
                    "server.log",
                    "--dir",
                    str(home),
                ],
                cwd=home,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=log,
                env=environment(home),
            )

            def query(*args):
                fields = list(map(str, args))
                if any(not word or any(c in word for c in "\r\n\t") for word in fields):
                    raise ValueError("invalid fixture command")
                worker.stdin.write(("\t".join(fields) + "\n").encode("ascii"))
                worker.stdin.flush()
                return reply(worker.stdout)

            try:
                if query("PING") != "PONG":
                    raise ValueError("startup control failed")
                yield query
                worker.stdin.close()
                if worker.wait(timeout=30) != 0:
                    raise ValueError("driver failed")
            except Exception as exc:
                if worker.poll() is not None:
                    error = (home / "stderr.log").read_text(errors="replace")[-900:]
                    server_log = home / "server.log"
                    if server_log.exists():
                        error += server_log.read_text(errors="replace")[-900:]
                    raise RuntimeError((worker.returncode, error)) from exc
                raise
            finally:
                if worker.poll() is None:
                    worker.kill()
                worker.wait()
                worker.stdin.close()
                worker.stdout.close()


def field(values, name):
    return dict(zip(values[::2], values[1::2], strict=True))[name]


def sequence(query, prior, additional, removed, drain, ident):
    """Return exact counters before deletion, after deletion and after reading."""

    def observe():
        (group,) = query("XINFO", "GROUPS", "k")
        return [field(group, "entries-read"), field(group, "lag")]

    def insert(start, count):
        for i in range(start, start + count):
            if query("XADD", "k", ident(i), "value", i) != ident(i):
                raise ValueError("entry ID drift")

    def advance(limit):
        return query("XREADGROUP", "GROUP", "g", "c", "COUNT", limit, "STREAMS", "k", ">")

    query("DEL", "k")
    if query("XGROUP", "CREATE", "k", "g", "$", "MKSTREAM") != "OK":
        raise ValueError("group")
    insert(1, prior)
    if prior and len(advance(prior)[0][1]) != prior:
        raise ValueError("incomplete prefix")
    insert(prior + 1, additional)
    start = observe()
    for i in removed:
        if query("XDEL", "k", ident(i)) != 1:
            raise ValueError("delete")
    interim = observe()
    result = advance(drain)
    delivered = [item[0] for item in result[0][1]] if result else []
    return [start, interim, observe(), delivered]


def probe(query):
    plain, prefix, single = [
        sequence(query, 2, 2, holes, 4, lambda n: f"0-{n}") for holes in ([], [1, 2, 3], [3])
    ]
    return dict(
        zip(
            NAMES,
            [
                plain[0] == prefix[0] == single[0] == [2, 2],
                plain[2:] == [[4, 0], ["0-3", "0-4"]],
                prefix[1][1] is None,
                prefix[2][0] == 4,
                prefix[2][1] == 0,
                single[1][1] is None,
                single[2][0] == 4,
                single[2][1] == 0,
            ],
            strict=True,
        )
    )


def grid(query):
    rows = []
    for prior, extra, drain in itertools.product((1, 3, 5), (3, 5), (1, 8)):
        patterns = (
            [],
            [1],
            [prior],
            [prior + 1],
            [prior + extra - 1],
            [1, prior + 1],
            list(range(1, prior + 2)),
        )
        for holes in dict.fromkeys(map(tuple, patterns)):
            rows.append(sequence(query, prior, extra, holes, drain, lambda n: f"{n * 5}-{n % 3}"))
    return rows


def literal(value):
    if value is None:
        return "{}"
    if isinstance(value, list):
        return "{" + " ".join(literal(q) for q in value) + "}"
    if not re.fullmatch(r"[a-zA-Z0-9_.:-]+", str(value)):
        raise ValueError("unexpected fixture field")
    return str(value)


def upstream(query, changes):
    """Run the added Tcl test verbatim. Forward its r calls to the real server."""
    patch = next(
        entry["patch"]
        for entry in json.loads(changes.read_bytes())
        if entry["filename"] == "tests/unit/type/stream-cgroups.tcl"
    )
    body = "\n".join(line[1:] for line in patch.splitlines() if line.startswith("+"))
    if body.count("test {") != 1 or body.count("assert_equal") != 4:
        raise ValueError("wrong regression fixture")
    program = (
        """proc r {args} {
    puts [join $args "\\t"]
    flush stdout
    if {[gets stdin data] < 0} {error "short reply"}
    return $data
}
proc test {name body} {uplevel 1 $body}
proc assert_equal {a b} {if {![string equal $a $b]} {incr ::failed}}
set failed 0
"""
        + body
        + "\nputs RESULT=$failed\n"
    )
    with tempfile.TemporaryDirectory(prefix="mtest-") as tmp:
        home = Path(tmp)
        path = home / "check.tcl"
        path.write_text(program)
        interpreter = shutil.which("tclsh")
        if not interpreter:
            raise ValueError("Tcl interpreter required")
        with subprocess.Popen(
            [interpreter, str(path)],
            env=environment(home),
            cwd=home,
            text=True,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        ) as process:
            result = None
            try:
                for command in process.stdout:
                    if command.startswith("RESULT="):
                        result = int(command.split("=")[1])
                        break
                    args = command.rstrip("\n").split("\t")
                    if args[0] not in {"DEL", "XGROUP", "XADD", "XREADGROUP", "XDEL", "XINFO"}:
                        raise ValueError("unrecognized fixture command")
                    value = query(*args)
                    data = literal(value)
                    print(
                        data[1:-1] if isinstance(value, list) else data,
                        file=process.stdin,
                        flush=True,
                    )
                if process.wait(timeout=40) != 0 or result is None:
                    raise ValueError(process.stderr.read()[-500:])
                return result == 0
            finally:
                if process.poll() is None:
                    process.kill()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", type=Path)
    parser.add_argument("--changes", type=Path)
    parser.add_argument("--reference", type=Path)
    options = parser.parse_args()
    binary, _ = build(options.build, Path(PATH).read_bytes())
    with server(binary) as run:
        if options.changes and options.reference:
            print(
                json.dumps(
                    {
                        "upstream": upstream(run, options.changes),
                        "grid": grid(run) == json.loads(options.reference.read_bytes()),
                    }
                )
            )
        else:
            print(json.dumps(probe(run)))
