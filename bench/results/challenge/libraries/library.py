"""Rebuild the exact Git pairs in a fresh directory. Never import or test upstream code."""

import argparse
import hashlib
import json
import os
import shlex
import subprocess
import tarfile
from pathlib import Path, PurePosixPath

REPORT = Path(__file__).with_name("library.json")
RECEIPT = "231b008236dea38dc64c5f3b591f7bec65c7b317ce31a53ea7eea1b43fa64786"
EXTRA = {
    "six.py": "https://raw.githubusercontent.com/benjaminp/six/1.17.0/six.py",
    "typing_extensions.py": "https://raw.githubusercontent.com/python/typing_extensions/4.13.2/src/typing_extensions.py",
    "dateutil.tgz": "https://codeload.github.com/dateutil/dateutil/tar.gz/1ae807774053c071acc9e7d3d27778fba0a7773e",
}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def verified(files, digest):
    hashes = {name: sha(data) for name, data in files.items()}
    encoded = json.dumps(hashes, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    check(sha(encoded.encode()) == digest, "selected file hashes differ")
    return files


def subset(archive, predicate):
    files = {}
    with tarfile.open(archive, mode="r:gz") as source:
        for member in source:
            path = member.name.partition("/")[2]
            if not member.isfile() or not predicate(path):
                continue
            name = PurePosixPath(path)
            check(
                not name.is_absolute() and path == name.as_posix() and path not in files, "bad path"
            )
            check(not set(name.parts).intersection({"..", ".git"}), "unsafe path")
            check(not any(v.startswith(".env") for v in name.parts), "unexpected file")
            check(path.isprintable() and member.size < 5_000_000, "unexpected archive member")
            files[path] = source.extractfile(member).read()
    return files


def snapshots(key, row, cache, profile):
    def archive(version):
        return cache / f"{key}-{version}.tgz"

    def test_file(path):
        if key == "3-8" and (
            path.startswith("tests/data/extras/")
            or path in ("tests/__init__.py", "tests/burntsushi.py")
        ):
            return True
        if key == "6-24" and path in ("tests/__init__.py", "tests/fixtures/__init__.py"):
            return True
        return path == row["tests"]

    def module(path):
        return (
            path.startswith(row["pkg"] + "/")
            and path.endswith(".py")
            and not path.endswith("/__main__.py")
        )

    tests = verified(subset(archive("before"), test_file), row["hashes"]["old_tests"])
    if key == "6-24":
        source = (cache / "typing_extensions.py").read_bytes()
        check(
            sha(source) == "a38f2a7004e54faa907112f33af6b34a33d71d4d2709bc392d28709748ebb5a8",
            "typing_extensions",
        )
        tests["typing_extensions.py"] = source
    if profile and row["profile"]["test_dependencies"]:
        files = subset(
            cache / "dateutil.tgz", lambda p: p.startswith("src/dateutil/") and p.endswith(".py")
        )
        deps = {path.removeprefix("src/"): b for path, b in files.items()}
        deps["six.py"] = (cache / "six.py").read_bytes()
        tests.update(verified(deps, row["profile"]["test_dependencies"]))
    for version in ("before", "after"):
        source = verified(subset(archive(version), module), row["hashes"][version + "_tree"])
        check(source.keys().isdisjoint(tests), "overlapping source")
        yield {**source, **tests}


def prepare(root, snapshots, expected):
    root.mkdir()
    env = {
        "PATH": os.defpath,
        "HOME": str(root),
        "LC_ALL": "C",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CEILING_DIRECTORIES": str(root.parent),
    }

    def git(*args, data=None):
        return subprocess.run(
            ["git", "-c", "core.hooksPath=/dev/null", *args],
            cwd=root,
            env=env,
            capture_output=True,
            input=data,
            check=True,
        ).stdout

    git("init", "-q", "--object-format=sha1", "-b", "before")
    stream = bytearray()
    previous = {}
    for i, (ref, files) in enumerate(zip(("before", "after"), snapshots, strict=True)):
        stream.extend(f"commit refs/heads/{ref}\nmark :{i + 1}\n".encode())
        stream.extend(
            f"committer Mosaic fixture <mosaic@localhost> 170000000{i} +0000\ndata 8\nfixture\n".encode()
        )
        if i:
            check(previous.keys() == files.keys(), "file set changed")
            stream.extend(b"from :1\n")
        for path, contents in sorted(files.items()):
            if previous.get(path) != contents:
                stream.extend(
                    f"M 100644 inline {path}\ndata {len(contents)}\n".encode() + contents + b"\n"
                )
        previous = files
        stream.extend(b"\n")
    git("fast-import", "--quiet", "--done", data=bytes(stream) + b"done\n")
    check(
        git("rev-parse", "before", "after").decode().splitlines()
        == [expected["before"], expected["after"]],
        "Git fixture mismatch",
    )
    git("checkout", "-q", "--detach", "before")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="a new, empty target for the Git pairs")
    parser.add_argument(
        "--cache", type=Path, help="existing pinned source archives and dependencies"
    )
    parser.add_argument(
        "--profile", action="store_true", help="prepare the supplementary pytest comparison"
    )
    args = parser.parse_args()
    check(sha(REPORT.read_bytes()) == RECEIPT, "library.json changed")
    data = json.loads(REPORT.read_bytes())
    urls = dict(EXTRA)
    for key, row in data["pairs"].items():
        for label in ("before", "after"):
            urls[f"{key}-{label}.tgz"] = (
                f"https://codeload.github.com/{row['repository']}/tar.gz/{row[label]}"
            )
    if not args.cache:
        for name, url in urls.items():
            print(
                shlex.join(
                    [
                        "curl",
                        "--fail",
                        "--location",
                        "--silent",
                        "--show-error",
                        "--output",
                        name,
                        url,
                    ]
                )
            )
        return
    root = args.directory.resolve()
    root.mkdir(exist_ok=False)
    jobs = []
    for key in data["order"]:
        row = data["pairs"][key]
        refs = (row["profile"] if args.profile else row)["local"]
        prepare(root / key, snapshots(key, row, args.cache, args.profile), refs)
        command = ["mosaic", "challenge", "--git", refs["before"], refs["after"]]
        if args.profile:
            for node in row["profile"]["pytest"]:
                command.extend(["--pytest", node])
            command.extend(["--budget", str(data["budget"]), "--json"])
        jobs.append((key, command, row["entry"]))
    for named in (False, True):
        for key, command, entry in jobs:
            argv = command + (["--call", entry] if named else [])
            print(f"(cd {shlex.quote(str(root / key))} && {shlex.join(argv)})")


if __name__ == "__main__":
    main()
