"""Combine partial file observations without inventing complete worker states."""

from __future__ import annotations

import hashlib
import re

from .edits import Space, bits
from .excerpts import project
from .workspace import digest


def _matches(content, prefix):
    """Check Git's advertised object prefix on both sides of an indexed diff."""
    if content is None:
        return not prefix.strip("0")
    data = content.encode()
    blob = b"blob %d\0" % len(data) + data
    return any(h(blob).hexdigest().startswith(prefix) for h in (hashlib.sha1, hashlib.sha256))


def decode(ws, patch, *, scope=None, archive=None):
    tree = ws.apply(patch, scope=scope)
    part = {p: t for p, t in tree.items() if t != ws.base[p]}
    if not part or not part.keys() < ws.base.keys() or (scope and not part.keys() <= scope):
        raise ValueError("expected changes on a strict subset of the editable files")
    # A truncated display can still be a syntactically applicable patch.
    # Require Git's index evidence for automated extraction from tool output.
    if archive is not None or re.search(rb"^index ", patch, re.MULTILINE):
        indexed = set()
        for block in re.split(r"^diff --git ", patch.decode(), flags=re.MULTILINE)[1:]:
            header = block.partition("\n")[0]
            path = next((p for p in part if header == f"a/{p} b/{p}"), None)
            match = re.search(
                r"^index ([0-9a-f]{4,64})\.\.([0-9a-f]{4,64})(?: [0-7]+)?$", block, re.MULTILINE
            )
            if (
                not path
                or path in indexed
                or not match
                or not _matches(ws.base[path], match[1])
                or not _matches(part[path], match[2])
            ):
                raise ValueError("partial diff has missing or inconsistent Git object IDs")
            indexed.add(path)
        if indexed != part.keys():
            raise ValueError("missing file evidence in partial diff")
    return part, {
        "paths": sorted(part),
        "archive": archive or digest(patch),
        "patch": digest(patch),
    }


def projected(ledger, snapshot):
    tree = ledger.observation(snapshot)
    meta = snapshot.get("fragment", {})
    return project(ledger.ws.base, tree, meta) if "lines" in meta else tree


def assemble(ledger, snapshots, **options):
    """Deduplicate complete and partial observations separately, in encounter order."""
    full, partial, excerpts = {}, {}, {}
    for snapshot in snapshots:
        group = (
            excerpts
            if "lines" in snapshot.get("fragment", {})
            else partial
            if "fragment" in snapshot
            else full
        )
        oid = snapshot["tree"]
        if oid not in group:
            group[oid] = projected(ledger, snapshot)
        if "fragment" in snapshot and sorted(group[oid]) != snapshot["fragment"]["paths"]:
            raise ValueError("fragment scope differs from stored observation")
    space = Space(
        ledger.ws.base,
        list(full.values()),
        ledger.ws.spec.get("requires"),
        fragments=list(partial.values()),
        excerpts=list(excerpts.values()),
        **options,
    )
    masks = dict(zip(full, space.originals, strict=True))
    masks.update(zip([*partial, *excerpts], space.fragments, strict=True))
    return space, masks, set(full)


def overlays(space, rows):
    """Replace all edits on each observed file, retaining the anchor everywhere else.

    Prefer observations unlike every complete input on those paths. When
    several such observations cover disjoint paths, also try them together.
    A changed coordinate or compatible union never counts as an execution.
    """
    sources = {0, *space.originals}
    anchors = sorted(
        sources.intersection(rows), key=lambda m: (-rows[m].bit_count(), m.bit_count(), m)
    )[:16]
    new, repeated = [], []
    for part in reversed(space.fragments):
        scope = 0
        for bit in bits(part):
            scope |= space.paths[space.items[bit].path]
        group = repeated if any(m & scope == part for m in sources) else new
        group.append((part, scope))

    plans = []
    used = 0
    together = []
    for part, scope in new:
        if not used & scope:
            together.append(part)
            used |= scope
    if len(together) > 1:
        plans.append((together, used))
    plans.extend(([part], scope) for part, scope in new + repeated)
    seen = set(sources)
    for anchor in anchors:
        for parts, scope in plans:
            mask = (anchor & ~scope) | sum(parts)
            if mask in seen or not space.valid(mask):
                continue
            seen.add(mask)
            yield mask, {"arm": "fragment", "anchor": anchor, "parts": parts}
