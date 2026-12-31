"""Use traces of failed executions to plan simultaneous experiments."""

from __future__ import annotations

import re
from itertools import combinations

from .edits import bits
from .quick import boundaries
from .separation import _views

MAX_PROFILES = 4


def shifted(space, blocks, mask):
    """Keep base edit IDs but shift the line windows after earlier changes."""
    if not mask:
        return blocks
    result = {}
    for path, regions in blocks.items():
        selected = mask & space.paths[path]
        if not selected or regions[0][2] is None:
            result[path] = regions
            continue
        if selected & ~sum(g for g, _, _ in regions):
            continue  # A generated edit outside known regions moved the coordinates.
        prior = 0
        windows = []
        for g, first, last in sorted(regions, key=lambda r: r[1]):
            delta = 0
            for bit in bits(g & selected):
                e = space.items[bit]
                old = space.base[path][e.start : e.end]
                delta += len(re.findall(r"\r\n?|\n", e.text or "")) - len(
                    re.findall(r"\r\n?|\n", old)
                )
            windows.append((g, first + prior, last + prior + delta))
            prior += delta
        result[path] = windows
    return result


def links(blocks, profile):
    """Which editable regions did each check visit on one measured program?"""
    reached = {}
    for name, regions in blocks.items():
        for mask, start, end in regions:
            tests = 0
            for key, value in profile.get(name, {}).items():
                if start <= int(key) and (end is None or int(key) <= end):
                    tests |= value
            for t in bits(tests):
                reached[t] = reached.get(t, 0) | mask

    return reached


def partition(reached, missing):
    """Join changes visited by one failing check. Keep broad checks in the gate."""
    groups = {}
    for t, mask in sorted(
        reached.items(), key=lambda item: (item[1].bit_count(), item[1], item[0])
    ):
        if not t & missing or mask.bit_count() > 6:
            continue
        overlaps = [g for g in groups if g & mask]
        if len(overlaps) > 1:
            continue
        tests = t
        if overlaps:
            other = overlaps[0]
            if (mask | other).bit_count() > 6:
                continue
            mask |= other
            tests |= groups.pop(other)
        groups[mask] = tests
    # Keep local guards when they fit. Global checks can span the whole
    # project and would turn all file changes into one enormous component.
    for mask in groups:
        for t, scope in reached.items():
            if not scope & ~mask:
                groups[mask] |= t
    return groups


def _choice(space, group, tests, rows, unknown, histories):
    good, bad, contrary = _views(group, tests, rows, unknown)
    # The same projected edits gave incompatible answers. Do not let a
    # disproved assignment keep steering the search.
    if contrary:
        return None
    for part in sorted(good, key=lambda m: (m.bit_count(), m)):
        if good[part] == tests:
            return part
    # When evaluation stops at the first failure, a later execution
    # can reach code that was invisible in the base. Prefer a different
    # setting on the smaller, earlier region. Every candidate still runs.
    avoid = set()
    for old, trace in histories.items():
        for test in bits(tests & ~rows[old]):
            scope = trace.get(test)
            if scope and not any(
                value & test and (m ^ old) & scope == 0 for m, value in good.items()
            ):
                avoid.add((scope, old & scope))
    candidates = set(good)
    for size in range(group.bit_count() + 1):
        for subset in combinations(bits(group), size):
            part = sum(subset)
            if space.valid(part):
                candidates.add(part)
    return min(
        candidates,
        key=lambda m: (
            sum((m & scope) == part for scope, part in avoid),
            m in good,
            -good.get(m, 0).bit_count(),
            bad.get(m, 0).bit_count(),
            m.bit_count(),
            m,
        ),
    )


def follow(space, blocks, rows, unknown, seen, test, observe, names, progress, limit, coupled):
    """Follow one failing path using only set inclusion between visited regions.

    Each step flips one observed edit. If the test now stops in a strict
    subset, try the rest. If it reaches a strict superset, keep the
    change for the next experiment. Never eliminate a program from the
    general search based on this heuristic.
    """

    def visited(m):
        profile = observe(m)
        if not profile:
            return 0
        return links(shifted(space, blocks, m), profile).get(test, 0)

    anchor = 0
    initial = scope = visited(0)
    if not scope:
        return
    original = rows[0]
    settled = 0
    profiled = {0}
    shown = []
    for _ in range(limit):
        available = scope & ~settled
        if not available:
            return
        # Code order often agrees with pipeline order. A failed guess
        # can identify several earlier steps at once.
        toggle = 1 << (available.bit_length() - 1)
        if coupled:
            # Paired delimiters are one choice. Retain the previously
            # observed prefix, including when a worker wrapped an expression.
            toggle |= space.wrappers.get(toggle, 0)
            if toggle & ~available:
                return
        trial = anchor ^ toggle
        if trial in profiled or not space.valid(trial) or not space.parses(trial):
            return
        if trial not in seen:
            yield (
                trial,
                {
                    "arm": "follow",
                    "anchor": anchor,
                    "check": names[test.bit_length() - 1],
                    "visited": scope,
                    "question": available,
                    "toggle": toggle,
                    "revealed": shown,
                },
            )
            shown = []
        if (
            len(profiled) >= limit
            or trial not in rows
            or unknown.get(trial)
            or rows[trial] != original
        ):
            return
        current = visited(trial)
        profiled.add(trial)
        if not current & toggle:
            return
        if current & scope == scope and current != scope:
            new = current ^ scope
            settled = scope
            anchor, scope = trial, current
            shown.append([anchor, test, new])
            progress.clear()
            progress.update(
                witness=anchor,
                check=names[test.bit_length() - 1],
                base_reached=initial,
                reached=scope,
                new=new,
            )
        elif current & scope == current and current != scope:
            settled |= current
        else:
            return


def advanced(space, progress):
    """Describe a measured extension without equating coverage and correctness."""
    locations = []
    for b in bits(progress["new"]):
        edit = space.items[b]
        line = (space.base[edit.path] or "").count("\n", 0, edit.start) + 1
        entry = {"path": edit.path, "base_edit_line": line}
        if entry not in locations:
            locations.append(entry)
        if len(locations) == 4:
            break
    return {
        "check": progress["check"],
        "base_edits_reached": progress["base_reached"].bit_count(),
        "witness_edits_reached": progress["reached"].bit_count(),
        "new_regions": locations,
    }


def experiments(
    space,
    rows,
    unknown,
    seen,
    target,
    observe,
    *,
    names=(),
    progress=None,
    live=False,
    coupled=True,
):
    """Each accepted answer must come from a subsequent ordinary execution."""
    missing = target ^ rows[0]
    if not missing or target.bit_length() > 1024 or len(rows) > 1024:
        return
    union = 0
    for m in space.originals:
        union |= m
    single = missing.bit_count() == 1
    if not (2 if single else 4) <= union.bit_count() <= 192:
        return
    blocks = {
        path: boundaries(space, path, group & union)
        for path, group in space.paths.items()
        if group & union
    }
    if sum(map(len, blocks.values())) < 2:
        return
    if single:
        if progress is not None:
            yield from follow(
                space,
                blocks,
                rows,
                unknown,
                seen,
                missing,
                observe,
                names,
                progress,
                MAX_PROFILES if live else 16,
                coupled,
            )
        return
    histories = {}
    reached = {}
    focus = 0
    unseen = union
    revealed = []
    for _ in range(8):
        # Revisit a failed trial only while parts of the implementation
        # are still unobserved. This phase spends at most four profiles.
        if (
            unseen
            and len(histories) < MAX_PROFILES
            and focus in rows
            and focus not in histories
            and not unknown.get(focus)
        ):
            profile = observe(focus)
            if not profile:
                return
            histories[focus] = links(shifted(space, blocks, focus), profile)
            for t, g in histories[focus].items():
                fresh = g & ~reached.get(t, 0)
                if focus and fresh and t & missing and len(revealed) < 8:
                    revealed.append([focus, t, fresh])
                reached[t] = reached.get(t, 0) | g
                if t & missing:
                    unseen &= ~g
        groups = partition(reached, missing)
        choices = []
        proposal = 0
        for group, tests in groups.items():
            part = _choice(space, group, tests, rows, unknown, histories)
            if part is not None:
                choices.append([group, tests, part])
                proposal |= part
        if len(choices) < 2 or not space.valid(proposal) or not space.parses(proposal):
            return
        focus = proposal
        if proposal in seen:
            if not unseen or proposal in histories or len(histories) >= MAX_PROFILES:
                return
            continue
        yield (
            proposal,
            {"arm": "trace-map", "choices": choices, "unseen": unseen, "revealed": revealed},
        )
        revealed = []
