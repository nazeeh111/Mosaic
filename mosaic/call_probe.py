"""Trace a nominated function in the normal unittest or pytest adapter.

Run only as a script under Python -I. Do not emit argument or return values.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import sys
from pathlib import Path


class Calls:
    def __init__(self, root, paths):
        self.source = str((root / paths[0]).resolve())
        self.observations = []
        self.tokens = []
        self.limit = False
        self.visits = []
        self.invalid = False

    @contextlib.contextmanager
    def test(self, index):
        start = len(self.observations)
        active = {}

        def record(frame, event, arg):
            if event == "return" and frame in active:
                pos, before = active.pop(frame)
                # A return event with None can also mean exceptional exit.
                if arg is not None and call_facts.scalar(arg):
                    data = repr((index, pos - start, before, arg)).encode()
                    self.tokens[pos] = hashlib.sha256(salt + data).hexdigest()
                return
            if event != "call" or self.limit:
                return
            func = frame.f_code
            if func.co_filename != self.source or func.co_qualname != target:
                return
            if len(self.observations) >= call_facts.MAX_CALLS:
                self.limit = True
                return
            if func.co_varnames[: func.co_argcount] != params:
                self.invalid = True
                return
            values = frame.f_locals
            args = tuple(values[p] for p in params)
            if all(call_facts.scalar(v) for v in args):
                active[frame] = len(self.tokens), args
            self.tokens.append(None)
            self.observations.append(call_facts.facts(args))

        prior = sys.getprofile()
        sys.setprofile(record)
        try:
            yield
        finally:
            if sys.getprofile() is not record:
                self.invalid = True
            sys.setprofile(prior)
            self.visits.append([index, len(self.observations) - start])

    @property
    def data(self):
        if self.limit or self.invalid:
            raise ValueError("incomplete function trace")
        return {
            "visits": self.visits,
            "columns": call_facts.catalog(self.observations),
            "tokens": self.tokens,
        }


if __name__ == "__main__":
    salt = bytes.fromhex(os.environ.pop("MOSAIC_CALL_SALT"))
    runner, target, raw = sys.argv[1:4]
    params = tuple(json.loads(raw))
    del sys.argv[1:4]
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import call_facts

    if runner == "unittest":
        import unittest_probe as adapter
    elif runner == "pytest":
        import pytest_probe as adapter
    else:
        raise ValueError("expected the bundled test adapter")
    sys.path.pop(0)
    if not os.environ.get("MOSAIC_COVERAGE"):
        raise ValueError("missing test roster")
    adapter.Coverage = Calls
    raise SystemExit(adapter.main())
