"""Record which named tests reached each line, without retrieving locals."""

import sys
from collections import defaultdict
from contextlib import contextmanager
from pathlib import Path


class Coverage:
    def __init__(self, root, paths):
        self.lookup = {str(Path(root, path).resolve()): path for path in paths}
        self.data = defaultdict(lambda: defaultdict(int))

    @contextmanager
    def test(self, index):
        bit = 1 << index

        def trace(frame, event, arg):
            path = self.lookup.get(frame.f_code.co_filename)
            if not path:
                return None
            lines = self.data[path]

            def local(current, kind, arg):
                if kind == "line":
                    lines[current.f_lineno] |= bit
                return local

            return local

        prior = sys.gettrace()
        sys.settrace(trace)
        try:
            yield
        finally:
            sys.settrace(prior)
