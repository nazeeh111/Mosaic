"""Use literal line displays only as proposals. Never interpret the shell command."""

from __future__ import annotations

import re

from .workspace import digest

# Deliberately narrower than sed syntax. No variables, redirects, globs,
# pipelines, expression lists or paths that could be another option.
_RANGE = re.compile(
    r"""sed -n (['"]?)([1-9][0-9]{0,6}),([1-9][0-9]{0,6})p\1 (?:-- )?(?:\./)?([\w@][\w@./+-]*)"""
)


def selection(command, paths):
    if isinstance(command, str) and len(command) <= 4096 and (match := _RANGE.fullmatch(command)):
        _, lo, hi, path = match.groups()
        if path in paths and 4 <= int(hi) - int(lo) + 1 <= 256:
            return path, int(lo), int(hi)
    return None


def identity(tree, meta):
    # A one-file display may have the same path set as a complete program.
    # Bind its kind and source interval into the ID. A missing tag must fail
    # closed instead of passing a fragment off as an observed whole file.
    if isinstance(meta, dict) and "lines" in meta:
        return digest(["excerpt-v1", meta, tree])
    return digest(tree)


def project(base, tree, meta):
    """Splice between unique pairs of boundary lines in the pinned source."""
    span = meta.get("lines")
    if (
        not isinstance(span, list)
        or len(span) != 2
        or not all(type(n) is int for n in span)
        or not 1 <= span[0] <= span[1] <= 9999999
        or not 4 <= span[1] - span[0] + 1 <= 256
        or len(tree) != 1
    ):
        raise ValueError("invalid excerpt interval")
    path, raw = next(iter(tree.items()))
    source = base.get(path)
    lo, hi = span
    if (
        not source
        or not isinstance(raw, str)
        or not raw.endswith("\n")
        or len(raw.encode()) > 65536
        or raw.count("\n") != hi - lo + 1
        or any(c in raw for c in ("\r", "\0", "\x1b"))
        or re.search(r"(?i)\b(?:truncated|output omitted|lines omitted)\b", raw)
    ):
        raise ValueError("incomplete line display")
    lines = raw[:-1].split("\n")
    left = "\n".join(lines[:2]) + "\n"
    right = "\n".join(lines[-2:]) + "\n"
    # Include line starts in the comparison, also for the first line.
    padded = "\n" + source
    start = padded.find("\n" + left)
    stop = padded.find("\n" + right)
    if (
        not left.strip()
        or not right.strip()
        or start < 0
        or start != padded.rfind("\n" + left)
        or stop != padded.rfind("\n" + right)
        or source.count("\n", 0, start) != lo - 1
        or stop < start + len(left)
        or source.count("\n", start, stop) > 256
    ):
        raise ValueError("missing, shifted or ambiguous excerpt anchors")
    candidate = source[:start] + raw + source[stop + len(right) :]
    if candidate == source or len(candidate.encode()) > 2_000_000:
        raise ValueError("unchanged or oversized excerpt proposal")
    return {path: candidate}
