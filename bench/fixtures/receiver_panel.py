"""Test subclass behavior against plain lists, independently of the implementation."""

import itertools
import json
import sys
from collections import Counter
from pathlib import Path


def panel():
    from sympy.combinatorics.permutations import Permutation

    class First(Permutation):
        pass

    class Second(First):
        pass

    def examples(cls, p):
        n = len(p)
        identity = list(range(n))
        row = list(p)
        inverse = [row.index(i) for i in identity]
        yield "construct", cls, row, lambda: cls(list(p))
        yield "copy", cls, row, lambda: cls(Permutation(list(p)))
        yield "resize", cls, row + [n], lambda: cls(cls(list(p)), size=n + 1)
        yield "inverse", cls, inverse, lambda: ~cls(list(p))
        yield "square", cls, [p[i] for i in p], lambda: cls(list(p)) ** 2
        yield "zero", cls, identity, lambda: cls(list(p)) ** 0
        yield "cancel", cls, identity, lambda: cls(list(p)) * cls(inverse)
        for q in itertools.permutations(identity):
            yield "compose", cls, [q[i] for i in p], lambda q=q: cls(list(p)) * cls(list(q))

    for n in range(1, 5):
        identity = list(range(n))
        for cls in (Permutation, First, Second):
            for p in itertools.permutations(identity):
                yield from examples(cls, p)


def main():
    sys.path[:0] = [str(Path.cwd()), sys.argv[1]]
    counts = Counter()
    failures = Counter()
    for name, cls, wanted, make in panel():
        counts[name] += 1
        try:
            obj = make()
            if obj.array_form != wanted or obj.size != len(wanted):
                failures[name + "/value"] += 1
            elif type(obj) is not cls:
                failures[name + "/type"] += 1
        except Exception as exc:  # noqa: BLE001 - separate error counts by exception class
            failures[name + "/" + type(exc).__name__] += 1
    print(json.dumps({"counts": counts, "failures": failures}, sort_keys=True))


if __name__ == "__main__":
    main()
