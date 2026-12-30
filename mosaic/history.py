"""Read complete first-parent snapshots by batching their deltas and distinct blobs."""

from __future__ import annotations

from .workspace import MAX_FILE, MAX_TOTAL, _parents, git, read_blobs, resolve


def branch_updates(repo, base, branch, scope=None):
    tip = resolve(repo, branch)
    ids = git(repo, "rev-list", "--first-parent", "--max-count=129", tip).decode().splitlines()
    if tip == base:
        raise ValueError("expected at least one commit newer than the task base")
    if base not in ids:
        raise ValueError(
            "expected between 1 and 128 commits after the base on the first-parent chain"
        )
    commits = list(reversed(ids[: ids.index(base)]))
    # Explicit parent IDs make a merge count as one step against its first
    # parent. --always includes empty commits, which still carry provenance.
    pairs = "".join(
        f"{child} {parent}\n" for child, parent in zip(commits, [base, *commits[:-1]], strict=True)
    )
    raw = git(
        repo,
        "diff-tree",
        "--stdin",
        "--always",
        "--raw",
        "--no-abbrev",
        "--no-renames",
        "--ignore-submodules=none",
        "--no-ext-diff",
        "--no-textconv",
        "-z",
        "-r",
        data=pairs.encode(),
    )
    updates = {}
    ancestors = {p for name in scope or () for p in _parents(name)}
    parts = iter(raw.split(b"\0"))
    for field in parts:
        if not field:
            continue
        if not field.startswith(b":"):
            current = field.decode()
            if len(updates) >= len(commits) or commits[len(updates)] != current:
                raise ValueError("unexpected Git history")
            changes = updates[current] = {}
            continue
        if not updates:
            raise ValueError("missing commit header")
        _, mode, _, oid, _ = field.split()
        path = next(parts, b"").decode()
        if not path:
            raise ValueError("missing Git path")
        if scope is not None and path not in scope:
            if path in ancestors or any(parent in scope for parent in _parents(path)):
                raise ValueError(f"editable path conflicts with tracked Git entry: {path}")
            continue  # Never read a blob outside an explicit task.
        if path in changes or mode not in (b"000000", b"100644", b"100755"):
            raise ValueError(f"unsupported Git entry (symlink or submodule) in branch: {path}")
        changes[path] = None if mode == b"000000" else oid
    if len(updates) != len(commits):
        raise ValueError("incomplete Git history")
    return updates


def branch_blobs(repo, chains, limit=MAX_TOTAL):
    # Check sizes before asking Git for contents. An edit that is later
    # reverted must meet exactly the same limits as a submitted version.
    oids = sorted({oid for c in chains for step in c.values() for oid in step.values() if oid})
    if not oids:
        return {None: None}
    rows = git(repo, "cat-file", "--batch-check", data=b"".join(h + b"\n" for h in oids))
    size = 0
    for oid, line in zip(oids, rows.splitlines(), strict=True):
        actual, kind, n = line.split()
        if actual != oid or kind != b"blob" or int(n) > MAX_FILE:
            raise ValueError("expected a regular source file up to 2 MB in branch")
        size += int(n)
        if size > limit:
            raise ValueError(f"branch inputs exceed {limit // 1_000_000} MB")
    values = {None: None}
    for oid, raw in zip(oids, read_blobs(repo, oids), strict=True):
        if b"\0" in raw:
            raise ValueError("expected UTF-8 branch source without NUL")
        values[oid] = raw.decode()
    return values


def walk_branch(base, chain, versions):
    tree = base
    for commit, changes in chain.items():
        tree = tree | {path: versions[oid] for path, oid in changes.items()}
        yield commit, tree
