"""Pinned Git inputs, isolated working copies and portable Git patches."""

from __future__ import annotations

import contextlib
import difflib
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from .edits import Tree, satisfies

MAX_FILE = 2_000_000
MAX_TOTAL = 256_000_000


def canonical(value):
    return json.dumps(
        value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    )


def digest(value):
    return hashlib.sha256(
        value if isinstance(value, bytes) else canonical(value).encode()
    ).hexdigest()


def path_ok(name):
    return (
        isinstance(name, str)
        and re.fullmatch(r"[\w.@+ /,-]+", name)
        and all(
            p not in ("", ".", "..", ".git", ".mosaic")
            and not p.endswith((" ", "."))
            and not p.endswith(".env")
            and not p.startswith(".env.")
            for p in name.lower().split("/")
        )
    )


def validate_tree(tree: Tree, paths):
    if not isinstance(tree, dict) or set(tree) != set(paths):
        raise ValueError("snapshot does not match editable paths")
    for data in tree.values():
        if data is not None and (
            not isinstance(data, str) or "\0" in data or len(data.encode()) > MAX_FILE
        ):
            raise ValueError("expected UTF-8 text up to 2 MB per editable file")
    return tree


def _git_env():
    return {
        "PATH": os.environ.get("PATH", os.defpath),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_TERMINAL_PROMPT": "0",
        "LC_ALL": "C",
    }


def git(repo, *args, data=None):
    env = _git_env()
    if args[0] == "apply":
        # A tempdir inside a repo otherwise inherits its prefix. Git can then
        # skip every hunk and exit zero, even with --no-index.
        env["GIT_CEILING_DIRECTORIES"] = str(Path(repo).resolve().parent)
    p = subprocess.run(
        ["git", "-C", str(repo), *args],
        input=data,
        capture_output=True,
        check=False,
        env=env,
        timeout=120,
    )
    if p.returncode:
        raise ValueError(p.stderr.decode(errors="replace").strip() or f"git {args[0]} failed")
    return p.stdout


def resolve(repo, ref):
    return (
        git(repo, "rev-parse", "--verify", "--end-of-options", ref + "^{commit}").decode().strip()
    )


def source_path(root, name):
    if not path_ok(name):
        raise ValueError(f"unsafe source path {name!r}")
    path = root
    for part in name.split("/"):
        path = path / part
        if path.is_symlink():
            raise ValueError(f"symlink on editable path {name}")
    return path


def read_tree(root, paths):
    if not root.is_dir():
        raise ValueError("worktree directory does not exist")
    tree = {}
    for name in paths:
        path = source_path(root, name)
        if path.exists():
            if not path.is_file() or path.stat().st_size > MAX_FILE:
                raise ValueError(f"expected a regular source file up to 2 MB at {name}")
            tree[name] = path.read_bytes().decode()
        else:
            tree[name] = None
    return validate_tree(tree, paths)


def expand(argv):
    tokens = {
        "{python}": sys.executable,
        "{unittest}": str(Path(__file__).with_name("unittest_probe.py")),
        "{pytest}": str(Path(__file__).with_name("pytest_probe.py")),
    }
    return [tokens.get(a, a) for a in argv]


def _check_command(cmd):
    if (
        not isinstance(cmd, list)
        or not cmd
        or not all(isinstance(a, str) and "\0" not in a for a in cmd)
        or not cmd[0]
    ):
        raise ValueError("each command must be a nonempty argv array")


def validate_spec(spec):
    allowed = {
        "version",
        "goal",
        "paths",
        "support",
        "checks",
        "probe",
        "requires",
        "isolate",
        "timeout",
        "epoch",
        "defer",
    }
    if not isinstance(spec, dict) or spec.get("version") != 1 or set(spec) - allowed:
        raise ValueError("expected a version 1 task with known fields")
    paths = spec.get("paths")
    if (
        not isinstance(paths, list)
        or not paths
        or not all(map(path_ok, paths))
        or len({p.casefold() for p in paths}) != len(paths)
    ):
        raise ValueError("expected distinct, safe relative paths")
    if any(a.casefold().startswith(b.casefold() + "/") for a in paths for b in paths):
        raise ValueError("editable file cannot be an editable directory")
    support = spec.get("support", [])
    if (
        not isinstance(support, list)
        or not all(map(path_ok, support))
        or len({p.casefold() for p in support}) != len(support)
    ):
        raise ValueError("support must list distinct relative Git files or directories")
    if not isinstance(spec.get("goal"), str) or not spec["goal"].strip():
        raise ValueError("describe the task goal")
    if (
        type(spec.get("timeout", 30)) not in (int, float)
        or not 0 < spec.get("timeout", 30) <= 86400
    ):
        raise ValueError("timeout must be in (0,86400]")
    if not isinstance(spec.get("requires", {}), dict):
        raise TypeError("requires must map editable paths to lists of editable paths")
    for name, deps in spec.get("requires", {}).items():
        if name not in paths or not isinstance(deps, list) or any(d not in paths for d in deps):
            raise ValueError("unknown dependency path")
    names = []
    if "probe" in spec:
        probe = spec["probe"]
        if (
            not isinstance(probe, dict)
            or set(probe) - {"distance"} != {"names", "argv"}
            or type(probe.get("distance", False)) is not bool
        ):
            raise ValueError("probe needs names, argv and optionally a distance flag")
        if not isinstance(probe["names"], list) or not probe["names"]:
            raise ValueError("probe requires a list of names")
        names.extend(probe["names"])
        _check_command(probe["argv"])
    if "checks" in spec:
        if not isinstance(spec["checks"], dict) or not spec["checks"]:
            raise ValueError("checks must map names to argv arrays")
        names.extend(sorted(spec["checks"]))
        for argv in spec["checks"].values():
            _check_command(argv)
    if "isolate" in spec:
        isolated = spec["isolate"]
        if not isinstance(isolated, dict) or not isolated:
            raise ValueError("isolate must map individual check names to editable paths")
        for name, scope in isolated.items():
            if (
                name not in spec.get("checks", {})
                or not isinstance(scope, list)
                or not scope
                or not all(isinstance(p, str) for p in scope)
                or len(set(scope)) != len(scope)
                or not set(scope) < set(paths)
            ):
                raise ValueError("isolate needs a named command and a proper subset of paths")
        if "probe" not in spec and isolated.keys() == spec["checks"].keys():
            raise ValueError("keep at least one check on the integrated program")
    if (
        not names
        or not all(isinstance(n, str) and n.strip() for n in names)
        or len(set(names)) != len(names)
    ):
        raise ValueError("expected distinct, nonempty check names")
    later = spec.get("defer", [])
    if (
        not isinstance(later, list)
        or not all(isinstance(n, str) and n in spec.get("checks", {}) for n in later)
        or len(set(later)) != len(later)
    ):
        raise ValueError("defer must name distinct individual check commands")
    return names


def _parents(name):
    while "/" in name:
        name = name.rsplit("/", 1)[0]
        yield name


def _tracked(repo, revision, paths, support):
    """Select the committed inputs before reading any blob contents."""
    editable = set(paths)
    included = set(support or ())
    missing = included.copy()
    ancestors = {p for name in paths for p in _parents(name)}

    entries = []
    size = 0
    for item in git(repo, "ls-tree", "-rlz", "--full-tree", revision).split(b"\0"):
        if not item:
            continue
        info, name = item.split(b"\t", 1)
        name = name.decode()
        mode, kind, oid, n = info.split()
        if any(
            p.endswith(".env") or p.startswith(".env.") or p == ".mosaic"
            for p in name.lower().split("/")
        ):
            continue
        if name in ancestors or not editable.isdisjoint(_parents(name)):
            raise ValueError(f"editable path conflicts with tracked Git entry: {name}")
        if support is not None:
            matched = included.intersection((name, *_parents(name)))
            if not matched and name not in editable:
                continue
            missing.difference_update(matched)
        if (
            mode not in (b"100644", b"100755")
            or kind != b"blob"
            or any(p.lower() in ("", ".", "..", ".git") for p in name.split("/"))
        ):
            raise ValueError(f"unsupported Git entry (symlink, submodule or unsafe path): {name}")
        size += int(n)
        if size > MAX_TOTAL:
            raise ValueError("checkout exceeds 256 MB, narrow the task support list")
        entries.append((name, oid, mode == b"100755"))
    if missing:
        raise ValueError(f"support path has no tracked input: {min(missing)}")
    blobs = read_blobs(repo, [oid for _, oid, _ in entries])
    for (name, _, executable), data in zip(entries, blobs, strict=True):
        yield name, data, executable


def read_blobs(repo, oids):
    """Read size-checked object IDs as raw bytes, without worktree filters."""
    if not oids:
        return
    raw = git(repo, "cat-file", "--batch", data=b"".join(oid + b"\n" for oid in oids))
    pos = 0
    for oid in oids:
        header = raw.index(b"\n", pos)
        actual, kind, length = raw[pos:header].split()
        end = header + 1 + int(length)
        if actual != oid or kind != b"blob" or raw[end : end + 1] != b"\n":
            raise ValueError("unexpected Git object")
        yield raw[header + 1 : end]
        pos = end + 1
    if pos != len(raw):
        raise ValueError("unexpected trailing Git data")


def _diff(path, old, new, executable):
    mode = "100755" if executable else "100644"
    yield f"diff --git a/{path} b/{path}\n"
    if old is None:
        yield f"new file mode {mode}\n"
    if new is None:
        yield f"deleted file mode {mode}\n"

    # Git splits on LF only. difflib.splitlines would split at lone CRs.
    def lines(s):
        return re.findall(r"[^\n]*\n|[^\n]+$", s or "")

    for line in difflib.unified_diff(
        lines(old),
        lines(new),
        fromfile=f"a/{path}" if old is not None else "/dev/null",
        tofile=f"b/{path}" if new is not None else "/dev/null",
    ):
        yield line
        if not line.endswith("\n"):
            yield "\n\\ No newline at end of file\n"


class Workspace:
    def __init__(self, repo: Path, state: Path, revision: str, spec: dict):
        self.repo = repo.resolve()
        self.state = state.resolve()
        self.revision = resolve(self.repo, revision)
        self.spec = spec
        self.names = validate_spec(spec)
        self.files = {
            name: (data, x)
            for name, data, x in _tracked(
                self.repo, self.revision, spec["paths"], spec.get("support")
            )
        }
        self.base = validate_tree(
            {p: self.files[p][0].decode() if p in self.files else None for p in spec["paths"]},
            spec["paths"],
        )
        self.key = digest([self.revision, spec])
        self.target = (1 << len(self.names)) - 1
        self.state.mkdir(parents=True, exist_ok=True)

    def admissible(self, tree):
        return satisfies(self.base, tree, self.spec.get("requires", {}))

    def commands(self):
        source = self.spec
        batch = [source["probe"]["argv"]] if "probe" in source else []
        return batch + list(source.get("checks", {}).values())

    def fingerprint(self):
        extra = {}
        for cmd in self.commands():
            for arg in cmd:
                if arg in ("{unittest}", "{pytest}"):
                    extra["{unittest}"] = digest(
                        Path(__file__).with_name("unittest_probe.py").read_bytes()
                    )
                if arg == "{pytest}":
                    from importlib import metadata

                    extra[arg] = digest(Path(expand([arg])[0]).read_bytes())
                    try:
                        extra["pytest_version"] = metadata.version("pytest")
                    except metadata.PackageNotFoundError:
                        extra["pytest_version"] = None
                if os.path.isabs(arg) and len(arg) < 1024 and Path(arg).is_file():
                    path = Path(arg)
                    if path.name.endswith(".env") or path.name.startswith(".env."):
                        raise ValueError("environment files are not test inputs")
                    extra[arg] = digest(path.read_bytes())
        return digest(
            # Pre-v2 verifications could be labeled after their test inputs changed.
            [
                "checked-v2",
                self.key,
                sys.executable,
                sys.version,
                sys.platform,
                os.getenv("PATH"),
                extra,
            ]
        )

    def require_fingerprint(self, expected):
        if self.fingerprint() != expected:
            raise ValueError(
                "test environment changed during measurement, rerun with stable inputs"
            )

    def patch(self, tree, *, base=None):
        validate_tree(tree, self.base)
        start = self.base if base is None else validate_tree(base, self.base)
        return "".join(
            line
            for p, old in sorted(start.items())
            if old != tree[p]
            for line in _diff(p, old, tree[p], self.files.get(p, (None, False))[1])
        ).encode()

    @contextlib.contextmanager
    def checkout(self, tree=None, *, sources_only=False):
        tree = self.base if tree is None else validate_tree(tree, self.base)
        with tempfile.TemporaryDirectory(prefix="mosaic-run-") as temp:
            root = Path(temp)
            if not sources_only:
                created = {root}
                for name, (data, x) in self.files.items():
                    if name in tree:
                        continue
                    path = root / name
                    if path.parent not in created:
                        path.parent.mkdir(parents=True, exist_ok=True)
                        created.add(path.parent)
                    path.write_bytes(data)
                    if x:
                        path.chmod(0o755)
            for name, source in tree.items():
                if source is not None:
                    path = root / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(source.encode())
                    if self.files.get(name, (None, False))[1]:
                        path.chmod(0o755)
            if read_tree(root, tree) != tree:
                raise ValueError("checkout mismatch")
            yield root

    @contextlib.contextmanager
    def worker_checkout(self, tree):
        """Create the same disposable Git repository for preflight and dispatch."""
        with self.checkout(tree) as root:
            git(root, "init", "-q", "-b", "main")
            git(root, "add", "-f", "--", ".")
            git(
                root,
                "-c",
                "user.name=Mosaic",
                "-c",
                "user.email=local@localhost",
                "-c",
                "core.hooksPath=" + os.devnull,
                "commit",
                "-q",
                "--allow-empty",
                "-m",
                "Task starting state",
            )
            yield root

    def apply(self, patch: bytes, *, scope=None, base=None, only=False):
        """Decode with Git. Explicit selection filters before applying any hunk."""
        if only and any(
            line.startswith((b"rename from ", b"rename to ", b"copy from ", b"copy to "))
            for line in patch.split(b"\n")
        ):
            raise ValueError("for file selection regenerate the patch with git diff --no-renames")
        # The validated editable paths exclude wildcard and escape characters.
        include = [f"--include={p}" for p in sorted(self.base)] if only else []
        start = self.base if base is None else validate_tree(base, self.base)
        if not patch:
            return start.copy()
        with self.checkout(start, sources_only=True) as root:
            changes = git(
                root,
                "apply",
                "--no-index",
                "--whitespace=nowarn",
                *include,
                "--numstat",
                "-z",
                "--apply",
                "-",
                data=patch,
            )
            for record in changes.split(b"\0"):
                if record:
                    name = record.split(b"\t", 2)[-1].decode()
                    if name not in self.base or (scope is not None and name not in scope):
                        raise ValueError(f"out-of-scope patch: {name}")
            for path in root.rglob("*"):
                name = path.relative_to(root).as_posix()
                if path.is_symlink():
                    raise ValueError("symlink in patch")
                if path.is_dir():
                    continue
                if name not in self.base:
                    raise ValueError(f"out-of-scope patch: {name}")
                if bool(path.stat().st_mode & 0o111) != self.files.get(name, (None, False))[1]:
                    raise ValueError(f"mode change in patch: {name}")
            return read_tree(root, self.base)
