"""Choose small, independently applicable examples of missing behavior."""

from __future__ import annotations

from .diagnosis import _eligible, labels
from .workspace import canonical, digest, git, read_tree


def check_budget(value):
    if type(value) is not int or value < 0:
        raise ValueError("example byte limit must be a nonnegative integer")


def choose(options, budget, *, work=65536):
    """Maximize covered checks, then minimize bytes, losses, count and sorted IDs.

    For each gain set only the cheapest way to obtain it matters. All
    future additions give the same union and add the same costs. Discard
    a dominated choice even if it used a different subset of examples.
    """
    check_budget(budget)
    singles = {}
    for key, (gain, size, losses) in options.items():
        if gain and size <= budget:
            cost = size, losses, 1, (key,)
            if gain not in singles or cost < singles[gain]:
                singles[gain] = cost
    frontier = {0: (0, 0, 0, ()), **singles}

    def rank(item):
        gain, cost = item
        return -gain.bit_count(), cost

    def best():
        return min(frontier.items(), key=rank)[1][-1]

    # Seed every singleton so even an interrupted expansion considers
    # late examples. Never treat a work-limited result as a proof.
    for gain, (size, losses, _, keys) in sorted(singles.items(), key=rank):
        for prior, (used, lost, count, chosen) in list(frontier.items()):
            if work <= 0:
                return best(), False
            work -= 1
            union = gain | prior
            if union == prior or size + used > budget:
                continue
            cost = size + used, losses + lost, count + 1, tuple(sorted(keys + chosen))
            if union not in frontier or cost < frontier[union]:
                frontier[union] = cost
    return best(), True


def prepare(ws, space, trace, task, witness, budget, confirm):
    """Score only fully observed alternatives. Recheck each selected program."""
    names = ws.names
    preserved = set(task["preserve"])
    keep = sum(1 << i for i, name in enumerate(names) if name in preserved)
    rows = {}
    options = {}
    for row in _eligible(trace, space.valid):
        gain = row["passed"] & ~keep
        if not gain or row.get("unknown"):
            continue
        tree = space.render(row["mask"])
        size = len(ws.patch(tree, base=witness))
        loss = keep & ~row["passed"]
        options[row["tree"]] = gain, size, loss.bit_count()
        rows[row["tree"]] = row
    selected, exact = choose(options, budget)
    patches = []
    covered = used = 0
    for key in selected:
        row = rows[key]
        tree = space.render(row["mask"])
        data = ws.patch(tree, base=witness)
        if digest(tree) != key or ws.apply(data, base=witness) != tree:
            raise ValueError("example patch did not apply to the witness")
        # A clean 'git apply --check' can still produce different bytes
        # when a project declares line endings or encodings in .gitattributes.
        with ws.worker_checkout(witness) as root:
            git(root, "apply", "-", data=data)
            if read_tree(root, witness) != tree:
                raise ValueError("worker Git settings changed the example bytes")
        gain, size, _ = options[key]
        used += size
        covered |= gain
        patches.append(
            {
                **confirm(row, tree),
                "gains": labels(gain, names),
                "losses": labels(keep & ~row["passed"], names),
                "bytes": size,
                "sha256": digest(data),
                "patch": data.decode(),
            }
        )
    return {
        "base": task["tree"],
        "limit": budget,
        "bytes": used,
        "covered": labels(covered, names),
        "candidates": len(options),
        "optimal": exact,
        "patches": patches,
    }


def stage(ledger, root, start, bundle):
    """Put code in a worker-only directory. Pass a small pointer to clients."""
    if bundle["base"] != digest(start):
        raise ValueError("example patches need the original witness")
    # A tracked .gitignore can negate a rule in .git/info/exclude.
    folder = root / ".git" / "mosaic-examples"
    folder.mkdir()
    entries = []
    used = 0
    for number, entry in enumerate(bundle["patches"], 1):
        data = ledger.ws.patch(ledger.tree(entry["tree"]), base=start)
        if digest(data) != entry["sha256"] or len(data) != entry["bytes"]:
            raise ValueError("changed example patch")
        used += len(data)
        path = folder / f"{number}.patch"
        path.write_bytes(data)
        entries.append({**entry, "path": path.relative_to(root).as_posix()})
    if used != bundle["bytes"] or used > bundle["limit"]:
        raise ValueError("example patch budget mismatch")
    manifest = folder / "manifest.json"
    data = canonical({**bundle, "patches": entries}).encode()
    manifest.write_bytes(data)
    return {
        "manifest": manifest.relative_to(root).as_posix(),
        "sha256": digest(data),
        "count": len(entries),
        "bytes": used,
    }
