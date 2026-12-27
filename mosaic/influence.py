"""Exchange local changes only when opposite improvements have distinct footprints."""

from __future__ import annotations

import itertools
from collections import defaultdict

from mosaic.edits import bits


def groups(space, mask):
    """Cluster edits close together on a common base, including conflicting choices."""
    for path, index in space.paths.items():
        old = space.base[path] or ""
        group = 0
        end = 0
        for bit in sorted(bits(mask & index), key=lambda b: space.items[b].key()):
            e = space.items[bit]
            if group and old.count("\n", end, e.start) > 2:
                yield path, group
                group = 0
            group |= bit
            end = max(end, e.end)
        if group:
            yield path, group


def _measured(space, mask, path, group, profile):
    """Map the region to its line span in this version, accounting for earlier edits."""
    old = space.base[path] or ""
    start = min(space.items[b].start for b in bits(group))
    stop = max(space.items[b].end for b in bits(group))
    offset = old.count("\n", 0, start) + 1
    cursor = start
    pieces = []
    for b in sorted(bits(space.paths[path] & mask), key=lambda b: space.items[b].key()):
        e = space.items[b]
        text = e.text or ""
        if e.start < start:
            offset += text.count("\n") - old.count("\n", e.start, e.end)
        elif e.start < stop or group & b:
            pieces.extend([old[cursor : e.start], text])
            cursor = e.end
    contents = "".join(pieces) + old[cursor:stop]
    limit = offset + contents.count("\n") + int(bool(contents and not contents.endswith("\n")))
    tests = 0
    for number, checks in profile.get(path, {}).items():
        if offset <= int(number) < limit:
            tests |= checks
    return tests


def proposals(space, rows, profiles):
    """Use only the zone where edits differ. No target text or synthesized branches."""
    candidates = {}
    masks = sorted(
        {0, *space.originals} & rows.keys() & profiles.keys(),
        key=lambda m: (-rows[m].bit_count(), m),
    )
    for a, b in itertools.combinations(masks[:32], 2):
        advantage = rows[a] & ~rows[b], rows[b] & ~rows[a]
        if not all(advantage):
            continue
        votes = defaultdict(int)
        for path, cluster in groups(space, a ^ b):
            reached = _measured(space, a, path, cluster, profiles[a]) | _measured(
                space, b, path, cluster, profiles[b]
            )
            x, y = (reached & m for m in advantage)
            if bool(x) == bool(y):
                continue
            votes[(a if x else b, x | y)] |= cluster

        for left, right in [(a, b), (b, a)]:
            marked = [
                (subset, tests) for (parent, tests), subset in votes.items() if parent == right
            ]
            if len(marked) > 1:
                all_edits, all_checks = 0, 0
                for subset, tests in marked:
                    all_edits |= subset
                    all_checks |= tests
                marked.insert(0, (all_edits, all_checks))
            for subset, tests in marked:
                mask = left ^ subset
                if mask in rows or not space.valid(mask):
                    continue
                loss = (rows[right] & ~rows[left] & ~tests).bit_count()
                rank = (-(rows[left] | tests).bit_count(), loss, subset.bit_count(), mask, left)
                record = {
                    "arm": "transfer",
                    "from": right,
                    "to": left,
                    "replace": subset,
                    "checks": tests,
                }
                if mask not in candidates or candidates[mask][0] > rank:
                    candidates[mask] = rank, record
    for mask, (rank, decision) in sorted(candidates.items(), key=lambda item: item[1][0]):
        if space.parses(mask):
            yield mask, decision
