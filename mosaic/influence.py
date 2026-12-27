"""Exchange local changes only when opposite improvements have distinct footprints."""

from __future__ import annotations

import heapq
import itertools
from collections import Counter, defaultdict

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


def _span(space, mask, path, group):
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
    return range(offset, limit)


def _measured(space, mask, path, group, profile):
    span = _span(space, mask, path, group)
    tests = 0
    for number, checks in profile.get(path, {}).items():
        if int(number) in span:
            tests |= checks
    return tests


def _pair(space, rows, profiles, a, b):
    advantage = rows[a] & ~rows[b], rows[b] & ~rows[a]
    if not all(advantage):
        return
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
        marked = [(subset, tests) for (parent, tests), subset in votes.items() if parent == right]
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
            yield rank, record


def proposals(space, rows, profiles):
    """Use only the zone where edits differ. No target text or synthesized branches."""
    candidates = {}
    masks = sorted(
        {0, *space.originals} & rows.keys() & profiles.keys(),
        key=lambda m: (-rows[m].bit_count(), m),
    )
    for a, b in itertools.combinations(masks[:32], 2):
        for rank, record in _pair(space, rows, profiles, a, b):
            mask = rank[3]
            if mask not in candidates or candidates[mask][0] > rank:
                candidates[mask] = rank, record
    for mask, (rank, decision) in sorted(candidates.items(), key=lambda item: item[1][0]):
        if space.parses(mask):
            yield mask, decision


def _bound(space, rows, regions, a, b, known=None, profile=None):
    """Optimistic rank of any new transfer with at most one profile in hand."""
    hits = []
    for path, group in regions:
        reached, open_span = 0, True
        if known is not None:
            reached = _measured(space, known, path, group, profile)
            # A region deleted on the other side cannot receive another hit there.
            open_span = bool(_span(space, a ^ b ^ known, path, group))
        hits.append((group, reached, open_span))
    best = None
    for left, right in ((a, b), (b, a)):
        # Transferring to left requires no check unique to left on either side.
        forbidden = rows[left] & ~rows[right]
        wanted = rows[right] & ~rows[left]
        allowed = [g for g, v, more in hits if not v & forbidden and (more or v & wanted)]
        choices = [(g.bit_count(), left ^ g) for g in allowed if left ^ g not in rows]
        if len(allowed) >= 2 and len(regions) > 2:
            # Any multi-region transfer toggles at least the two smallest groups.
            # Toggling every region just gives the other parent, already measured.
            size = sum(heapq.nsmallest(2, (g.bit_count() for g in allowed)))
            choices.append((size, 0))
        if choices:
            rank = (-(rows[a] | rows[b]).bit_count(), 0, *min(choices), left)
            best = rank if best is None else min(best, rank)
    return best


def on_demand(space, rows, masks, observe):
    """Generate the eager stream, requesting profiles only to settle contenders.

    A profile is shared by all pairs using its version. The original pair
    position breaks ties, including identical masks with different provenance.
    """
    rows = dict(rows)
    pending = []
    ready = []
    degree = Counter()
    profiles = {}
    emitted = set()
    for i, (a, b) in enumerate(itertools.combinations(masks, 2)):
        if not (rows[a] & ~rows[b] and rows[b] & ~rows[a]):
            continue
        regions = list(groups(space, a ^ b))
        bound = _bound(space, rows, regions, a, b)
        if bound is not None:
            pending.append((bound, i, a, b, regions))
            degree.update((a, b))
    heapq.heapify(pending)
    while pending or ready:
        if ready and (not pending or ready[0][:2] < pending[0][:2]):
            rank, _, decision = heapq.heappop(ready)
            mask = rank[3]
            if mask not in emitted:
                emitted.add(mask)
                if space.parses(mask):
                    yield mask, decision
            continue
        bound, i, a, b, regions = heapq.heappop(pending)
        if any(m in profiles and profiles[m] is None for m in (a, b)):
            continue
        if a not in profiles and b not in profiles:
            first = max((a, b), key=degree.get)
            profiles[first] = observe(first)
            if profiles[first] is None:
                continue
        if a not in profiles or b not in profiles:
            known, missing = (a, b) if a in profiles else (b, a)
            tighter = _bound(space, rows, regions, a, b, known, profiles[known])
            if tighter is None:
                continue
            if tighter > bound:
                heapq.heappush(pending, (tighter, i, a, b, regions))
                continue
            profiles[missing] = observe(missing)
            if profiles[missing] is None:
                continue
        for rank, decision in _pair(space, rows, profiles, a, b):
            heapq.heappush(ready, (rank, i, decision))
