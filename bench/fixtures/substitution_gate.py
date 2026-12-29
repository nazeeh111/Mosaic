"""Call all nine checks mapped to the archived issue, failing closed on runner errors."""

import json
import runpy
import sys

NAMES = [
    "test_CondSet",
    "test_CondSet_intersect",
    "test_issue_9849",
    "test_simplified_FiniteSet_in_CondSet",
    "test_free_symbols",
    "test_subs_CondSet",
    "test_subs_CondSet_tebr",
    "test_dummy_eq",
    "test_contains",
]


def check(path):
    module = runpy.run_path(path)
    if {n for n in module if n.startswith("test_")} != {*NAMES, "test_failing_contains"}:
        raise ValueError("different upstream test set")
    verdict = {}
    for name in NAMES:
        try:
            module[name]()
        except AssertionError:
            verdict[name] = False
        else:
            verdict[name] = True
    return verdict


if __name__ == "__main__":
    print(json.dumps(check(sys.argv[3])))
