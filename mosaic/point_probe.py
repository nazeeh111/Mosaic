"""Collect predicate values at the actual evaluation of a proposed branch.

A temporary source copy contains inert marker calls. This adapter records
the calling frame at each marker and never reads a value from the tests.
"""

from __future__ import annotations

import contextlib
import os
import sys
from collections import defaultdict
from pathlib import Path

if __package__:
    from . import context_probe as facts
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import context_probe as facts

    sys.path.pop(0)


class Points:
    def __init__(self, root, paths):
        self.markers = {}
        for i, label in enumerate(paths):
            if label:
                path, _, _, names, attrs, token = label
                self.markers[(token,)] = (
                    str(i),
                    str((Path(root) / path).resolve()),
                    facts.columns(names, attrs),
                )
        self.data = {}
        self.count = 0

    @contextlib.contextmanager
    def test(self, index):
        samples = defaultdict(set)
        hits = defaultdict(int)

        def visit(frame, event, arg):
            if event != "call" or frame.f_code.co_name != "<lambda>":
                return
            marker = self.markers.get(frame.f_code.co_varnames)
            if marker is None:
                return
            site, path, terms = marker
            owner = frame.f_back
            if owner is None or owner.f_code.co_filename != path:
                raise ValueError("unexpected marker location")
            hits[site] += 1
            if hits[site] > facts.MAX_HITS or len(samples[site]) > facts.MAX_ROWS:
                return
            self.count += 1
            if self.count > 16384:
                raise ValueError("too many observation points")
            local = owner.f_locals
            names = ("type", "hasattr", "issubclass", *(t.__name__ for t in facts.TYPES))
            # A builtin assigned later in the function is already shadowed.
            defined = {
                n
                for n in names
                if n in local
                or n in owner.f_globals
                or n in owner.f_code.co_varnames
                or n in owner.f_code.co_freevars
            }
            samples[site].add(facts.observations(terms, local, defined))

        previous = sys.getprofile()
        sys.setprofile(visit)
        try:
            yield
        finally:
            changed = sys.getprofile() is not visit
            sys.setprofile(previous)
            if changed or not 0 <= index < facts.MAX_TESTS:
                raise ValueError("incomplete profile")
            for key, count in hits.items():
                rows = self.data.setdefault(key, {})
                if str(index) in rows:
                    raise ValueError("duplicate test")
                rows[str(index)] = (
                    None
                    if count > facts.MAX_HITS or len(samples[key]) > facts.MAX_ROWS
                    else [list(v) for v in sorted(samples[key])]
                )


if __name__ == "__main__":
    runner = sys.argv.pop(1)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    if runner == "unittest":
        import unittest_probe as adapter
    elif runner == "pytest":
        import pytest_probe as adapter
    else:
        raise ValueError("expected a bundled test adapter")
    sys.path.pop(0)
    if not os.environ.get("MOSAIC_COVERAGE"):
        raise ValueError("missing test roster")
    adapter.Coverage = Points
    raise SystemExit(adapter.main())
