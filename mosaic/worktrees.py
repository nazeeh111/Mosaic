"""Read commits, the index and tracked changes without checking anything out."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .history import branch_blobs, branch_updates, walk_branch
from .workspace import digest, git, read_tree, resolve, source_path


def changes(repo, tip=None, *, scope=()):
    """Read raw identities relative to a commit, or dirty names relative to the index."""
    # Use plumbing. Ordinary git diff can refresh the caller's index
    # even with optional locks disabled.
    command = ("diff-index", "--cached") if tip else ("diff-files",)
    raw = git(
        repo,
        "--no-optional-locks",
        "--no-replace-objects",
        "--literal-pathspecs",
        "-c",
        "core.fsmonitor=false",
        *command,
        "--raw",
        "--no-abbrev",
        "--no-renames",
        "--no-ext-diff",
        "--no-textconv",
        "--ignore-submodules=none",
        "--ita-invisible-in-index",
        "-z",
        *([tip] if tip else []),
        "--",
        *sorted(scope),
    )
    result = {}
    check = {}
    parts = iter(raw.split(b"\0"))
    for header in parts:
        if not header:
            continue
        old, mode, previous, oid, status = header.split()
        name = next(parts, b"").decode()
        if not name or name in result or (scope and name not in scope):
            raise ValueError("ambiguous worktree path")
        if status not in (b"M", b"A", b"D") or mode not in (b"000000", b"100644", b"100755"):
            raise ValueError(f"expected a resolved regular file in worktree: {name}")
        if mode != b"000000" and mode != (b"100644" if old == b":000000" else old[1:]):
            raise ValueError(f"unsupported file mode change: {name}")
        result[name] = None if mode == b"000000" else oid
        if tip is None and status == b"M":
            if not source_path(repo, name).is_file():
                raise ValueError(f"expected a regular worktree file: {name}")
            check[name] = previous
    if check:
        # In a fresh worktree, timestamps alone can flag thousands of
        # files. Compare literal blob IDs without filters or object writes.
        # source_path rules out embedded newlines and quoted Git paths.
        actual = git(
            repo,
            "hash-object",
            "--no-filters",
            "--stdin-paths",
            data="".join(name + "\n" for name in check).encode(),
        )
        for name, oid in zip(check, actual.splitlines(), strict=True):
            if check[name] == oid:
                del result[name]
    return result


def staged(repo, anchor, start):
    """Read only the declared files in a disposable worker's own index."""
    index = repo / ".git" / "index"
    if not index.is_file() or index.is_symlink():
        raise ValueError("worker index is unavailable")
    delta = changes(repo, anchor, scope=start)
    versions = branch_blobs(repo, [{"staged": delta}])
    return start | {path: versions[value] for path, value in delta.items()}


@dataclass(frozen=True)
class Worktree:
    repo: Path
    tip: str
    chain: dict
    index: dict
    dirty: dict
    scope: tuple = ()

    @classmethod
    def inspect(cls, path, base, *, scope=()):
        root = path.resolve()
        if Path(git(root, "rev-parse", "--show-toplevel").decode().rstrip("\n")).resolve() != root:
            raise ValueError("supply the top-level directory of the worktree")
        index = Path(
            git(root, "rev-parse", "--path-format=absolute", "--git-path", "index")
            .decode()
            .rstrip("\n")
        )
        if not index.is_file() or index.is_symlink():
            raise ValueError("worktree index is unavailable")
        tip = resolve(root, "HEAD")
        chain = branch_updates(root, base, tip, scope or None) if tip != base else {}
        return cls(
            root,
            tip,
            chain,
            changes(root, tip, scope=scope),
            changes(root, scope=scope),
            tuple(scope),
        )

    def paths(self):
        return (
            set(self.index) | set(self.dirty) | {p for edits in self.chain.values() for p in edits}
        )

    def read(self, base):
        """Return only stable observations. A concurrent edit invalidates the batch."""
        versions = branch_blobs(self.repo, [self.chain, {"index": self.index}])
        run = "worktree-" + digest(str(self.repo))
        current = base
        for commit, current in walk_branch(base, self.chain, versions):
            yield run, "git-" + commit, current
        index = current | {p: versions[oid] for p, oid in self.index.items()}
        if index != current:
            yield run, "staged", index
        dirty = read_tree(self.repo, self.dirty)
        if (
            resolve(self.repo, "HEAD") != self.tip
            or changes(self.repo, self.tip, scope=self.scope) != self.index
            or changes(self.repo, scope=self.scope) != self.dirty
            or read_tree(self.repo, self.dirty) != dirty
        ):
            raise ValueError("worktree changed during capture, retry after the edits settle")
        working = index | dirty
        if working != index:
            yield run, "working", working
