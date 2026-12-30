"""Restore the sealed panel, audit its receipts, or print its exact CLI invocations."""

import argparse
import hashlib
import json
import os
import shlex
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIGEST = "c54167c5f9c07a62380e7368cde4e559f151c764df578d3180201f27ccc57fe7"
DEVELOPMENT = "84f025bea670d20b5a179d970ba0cf954ef5074cb00f3e7cc9959678f532974e"


def require(ok, what):
    if not ok:
        raise ValueError(what)


def verify(data, expected):
    require(hashlib.sha256(data).hexdigest() == expected, "SHA-256 mismatch")
    return data


def store(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        require(path.read_bytes() == data, f"existing file differs at {path}")
    else:
        with path.open("xb") as handle:
            handle.write(data)


def project(base, key, pair, cache):
    sources = {}
    for name, recipe in pair["files"].items():
        rev = "fix" if name.startswith(("fix/", "sealed/")) else "old"
        buf = bytearray()
        for prefix, path, digest, lo, hi in recipe["spans"]:
            if (rev, path) not in sources:
                url = f"https://raw.githubusercontent.com/{pair['repo']}/{pair[rev]}/{path}"
                if cache:
                    data = (cache / key / rev / path).read_bytes()
                else:
                    with urllib.request.urlopen(url, timeout=60) as response:
                        data = response.read(400001)
                sources[rev, path] = verify(data, digest).splitlines(keepends=True)
            buf.extend(prefix.encode())
            buf.extend(b"".join(sources[rev, path][lo - 1 : hi]))
        store(base / name, verify(bytes(buf), recipe["sha256"]))


def git(repo, *args, data=None):
    env = {
        "PATH": os.environ["PATH"],
        "HOME": str(repo),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_TERMINAL_PROMPT": "0",
        "LC_ALL": "C",
    }
    return subprocess.run(
        ["git", *args],
        input=data,
        cwd=repo,
        env=env,
        check=True,
        stdout=subprocess.PIPE,
        timeout=60,
    ).stdout


def history(base, pair):
    repo = base / "git"
    module = pair["entry"].split(":")[0]
    tests = pair["early"]
    if not repo.exists():
        repo.mkdir()
        git(repo, "init", "-q", "--initial-branch=panel", "--template=")
        stream = bytearray()

        def add(line):
            stream.extend(line.encode() + b"\n")

        for index, version in enumerate(["old", "fix"], 1):
            add("commit refs/heads/panel")
            add(f"mark :{index}")
            add(f"committer Transfer <transfer@example.invalid> 170000000{index} +0000")
            add("data 7")
            add(f"trial {index}")
            if index == 2:
                add("from :1")
            files = {
                module: (base / version / module).read_bytes(),
                tests: (base / "early" / tests).read_bytes(),
                "pytest.ini": b"[pytest]\ntestpaths = tests\n",
            }
            for name, content in files.items():
                add("M 100644 inline " + name)
                add(f"data {len(content)}")
                stream.extend(content + b"\n")
            add("")
        add("done")
        git(repo, "fast-import", "--quiet", data=bytes(stream))
    ids = git(repo, "rev-list", "--reverse", "HEAD").decode().splitlines()
    expected = [pair["versions"][v] for v in ("old", "fix")]
    require(ids == expected, "unexpected local history")
    require(
        git(repo, "diff", "--name-only", *ids).decode().splitlines() == [module],
        "earlier tests must be identical in both revisions",
    )
    for rev in ids:
        actual = git(repo, "show", rev + ":" + tests)
        require(actual == (base / "early" / tests).read_bytes(), "unsealed test bytes")
    return repo


def audit(receipt):
    verify((ROOT / "judge.py").read_bytes(), receipt["scorer"])
    sys.path.insert(0, str(ROOT))
    from judge import exact, historical

    for arm in receipt["cohort"]["order"]:
        rows = [r for r in receipt["observations"] if r["arm"] == arm]
        require(
            sorted(r["id"] for r in rows) == sorted(receipt["cohort"]["pairs"]), "incomplete arm"
        )
        for row in rows:
            if not row.get("replayed"):
                require(row["exit"] == 2 and row["status"] == "no_json", "unknown exclusion")
                continue
            key, args = row["id"], row["arguments"]
            old, fixed = row["outcomes"]
            require(old != fixed and row["target"], "difference did not replay")
            require(row["historical"] == historical(key, args, old, fixed), "incorrect label")
            require(row["exact"] == exact(key, args), "incorrect exact match")
        print(
            arm,
            len(rows),
            "cases,",
            sum(bool(r.get("replayed")) for r in rows),
            "differences,",
            sum(bool(r.get("historical")) for r in rows),
            "historical,",
            sum(bool(r.get("exact")) for r in rows),
            "exact",
        )

    later = json.loads(verify((ROOT / "development.json").read_bytes(), DEVELOPMENT))
    rows = later["rows"]
    require(rows.keys() == receipt["cohort"]["pairs"].keys(), "changed cohort")
    for key, row in rows.items():
        pair = receipt["cohort"]["pairs"][key]
        require(row["call"] == pair["entry"] and row["target"], "wrong function")
        require(row["observations"]["attempted"] <= 128, "budget")
        require(row["cost"]["recovery_model_calls"] == 0, "unexpected inference")
        a, b = row["outcomes"]
        checks = row["checks"]
        require(len(checks) == 4 and all(c["rc"] == 0 for c in checks), "incomplete replay")
        digests = [c["stdout"] for c in checks]
        require(digests == digests[::-1] and digests[0] != digests[1], "unstable replay")
        require(row["historical"] == historical(key, row["arguments"], a, b), "wrong defect")
        require(row["exact"] == exact(key, row["arguments"]), "wrong exact-match label")
    print(
        "development",
        len(rows),
        "cases,",
        sum(bool(r["historical"]) for r in rows.values()),
        "historical,",
        sum(r["exact"] for r in rows.values()),
        "exact",
    )


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("audit", "prepare", "commands"))
    parser.add_argument("directory", nargs="?", type=Path)
    parser.add_argument("--cache", type=Path)
    args = parser.parse_args()
    receipt = json.loads(verify((ROOT / "transfer.json").read_bytes(), DIGEST))
    cohort = receipt["cohort"]
    if args.action == "audit":
        return audit(receipt)
    if args.directory is None:
        parser.error("prepare and commands require a scratch directory")
    base = args.directory.absolute()
    if args.action == "prepare":
        for key, pair in sorted(cohort["pairs"].items()):
            project(base / key, key, pair, args.cache)
            print(key, history(base / key, pair))
        return
    print("# Mosaic commit", cohort["policy"])
    for mode in cohort["order"]:
        for key, pair in sorted(cohort["pairs"].items()):
            repo = history(base / key, pair)
            cmd = [
                "mosaic",
                "challenge",
                "--git",
                pair["versions"]["old"],
                pair["versions"]["fix"],
                "--pytest",
                pair["early"],
                "--budget",
                str(cohort["budget"]),
                "--json",
            ]
            if mode == "named":
                cmd.extend(["--call", pair["entry"]])
            print(f"(cd {shlex.quote(str(repo))} && {shlex.join(cmd)})")


if __name__ == "__main__":
    main()
