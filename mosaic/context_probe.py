"""Observe finite source predicates at entry to a changed statement.

This file is also a standalone adapter under isolated Python. Never ship
a live object, a string from a test, an object ID, or a class name back
to the planner. Unknown predicates have a separate validity bit.
"""

from __future__ import annotations

import contextlib
import inspect
import itertools
import os
import sys
import types
from collections import defaultdict
from pathlib import Path

TYPES = (list, tuple, dict, set, str, bytes, bool, int, float)
CONTAINERS = TYPES[:6]
SCALARS = (*TYPES, type(None), frozenset, complex)
MISSING = object()
UNKNOWN = object()
MAX_HITS = 256
MAX_ROWS = 64
MAX_TESTS = 512
MAX_COLUMNS = 512


def columns(paths, attributes):
    """Use only names present in the production code. No fitted constants."""
    peers = defaultdict(list)
    for name in paths:
        if "." in name:
            peers[name.rsplit(".", 1)[1]].append(name)
    terms = [("present", p, "") for p in attributes if p in paths]
    for group in peers.values():
        for x, y in itertools.combinations(group, 2):
            terms.append(("same", x, y))
    for name in paths:
        if "." in name and name not in attributes:
            continue
        terms.extend([("none", name, ""), ("truth", name, "")])
        if "." not in name:
            terms.extend(("type", name, t.__name__) for t in TYPES)
            terms.extend(("subtype", name, t.__name__) for t in CONTAINERS)
    return terms[:MAX_COLUMNS]


def _plain(value, field):
    """Inspect ordinary instance storage. Never run a property or custom lookup."""
    if value is UNKNOWN or value is MISSING:
        return UNKNOWN
    try:
        cls = type(value)
        if inspect.getattr_static(cls, "__getattribute__") is not object.__getattribute__:
            return UNKNOWN
        item = inspect.getattr_static(value, field, MISSING)
        if item is MISSING:
            if inspect.getattr_static(cls, "__getattr__", MISSING) is not MISSING:
                return UNKNOWN
            return MISSING
        if (
            type(item) is not types.FunctionType
            and inspect.getattr_static(type(item), "__get__", MISSING) is not MISSING
        ):
            return UNKNOWN
        return item
    except (TypeError, AttributeError):
        return UNKNOWN


def observations(terms, local, defined):
    cache = {}

    def lookup(path):
        if path not in cache:
            if "." in path:
                base, field = path.rsplit(".", 1)
                cache[path] = _plain(lookup(base), field)
            else:
                cache[path] = local.get(path, UNKNOWN)
        return cache[path]

    valid = values = 0
    for i, (op, name, arg) in enumerate(terms):
        value = lookup(name)
        if value is UNKNOWN:
            continue
        kind = type(value)
        if op == "present":
            if "hasattr" in defined:
                continue
            bit = value is not MISSING
        elif value is MISSING:
            continue
        elif op == "same":
            other = lookup(arg)
            if (
                other is UNKNOWN
                or other is MISSING
                or any(kind is t or type(other) is t for t in SCALARS)
            ):
                continue
            bit = value is other
        elif op == "none":
            bit = value is None
        elif op == "truth":
            if not any(kind is t for t in (*CONTAINERS, bool)):
                continue
            bit = bool(value)
        elif op in ("type", "subtype"):
            if arg in defined or "type" in defined or "issubclass" in defined:
                continue
            target = next(t for t in TYPES if t.__name__ == arg)
            bit = kind is target
            if op == "subtype":
                bit = not bit and any(
                    base is target for base in type.__getattribute__(kind, "__mro__")
                )
        else:
            raise ValueError("unknown predicate")
        valid |= 1 << i
        if bit:
            values |= 1 << i
    return valid, values


class Context:
    def __init__(self, root, paths):
        self.by_file = defaultdict(lambda: defaultdict(list))
        self.data = {}
        self.count = 0
        for i, label in enumerate(paths):
            if not label:
                continue
            file, owner, line, names, attrs = label
            file = str((Path(root) / file).resolve())
            self.by_file[file][owner, line].append((str(i), columns(names, attrs)))

    @contextlib.contextmanager
    def test(self, index):
        hits = defaultdict(int)
        seen = defaultdict(set)

        def entry(frame, event, arg):
            code = frame.f_code
            entries = self.by_file.get(code.co_filename)
            if not entries:
                return None
            owner = getattr(code, "co_qualname", None)

            def record(f, kind, value):
                if kind != "line":
                    return record
                fields = entries.get((owner, f.f_lineno))
                if owner is None:
                    fields = [
                        p
                        for (name, line), group in entries.items()
                        if line == f.f_lineno and name.split(".")[-1] == code.co_name
                        for p in group
                    ]
                for site, tests in fields or ():
                    hits[site] += 1
                    if hits[site] > MAX_HITS or len(seen[site]) > MAX_ROWS:
                        continue
                    if self.count >= 16384:
                        raise ValueError("trace exceeded the observation limit")
                    self.count += 1
                    local = f.f_locals
                    defined = {
                        n
                        for n in ("type", "hasattr", "issubclass", *(t.__name__ for t in TYPES))
                        if n in local or n in f.f_globals
                    }
                    seen[site].add(observations(tests, local, defined))
                return record

            return record

        previous = sys.gettrace()
        sys.settrace(entry)
        try:
            yield
        finally:
            changed = sys.gettrace() is not entry
            sys.settrace(previous)
            if changed or not 0 <= index < MAX_TESTS:
                raise ValueError("incomplete observation")
            for key, count in hits.items():
                rows = self.data.setdefault(key, {})
                if str(index) in rows:
                    raise ValueError("repeated test")
                rows[str(index)] = (
                    None
                    if count > MAX_HITS or len(seen[key]) > MAX_ROWS
                    else [list(pair) for pair in sorted(seen[key])]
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
    adapter.Coverage = Context
    raise SystemExit(adapter.main())
