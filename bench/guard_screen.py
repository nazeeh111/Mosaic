"""Screen the archived diffs, without checking out or executing any submitted code."""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

from mosaic.edits import Edit
from mosaic.guard_scope import _category

from . import recurrence


def survey(include_unconfirmed):
    choices = defaultdict(list)

    def observe(case, key, patch):
        for path, old, new in recurrence.blocks(patch):
            fragment = Edit(path, 1, 2 if old else 1, "\n".join(new) + "\n")
            if signal := _category(fragment):
                early, selector, terms = signal
                choices[case, path, selector].append((key, early, set(terms)))

    summary = recurrence.screen(include_unconfirmed, observe=observe)
    hits, starts = set(), set()
    for (case, _, _), rows in choices.items():
        for key, early, terms in rows:
            if not early:
                continue
            starts.add(case)
            for other, guard, values in rows:
                if (
                    key == other
                    or len(terms | values) > 8
                    or len({type(t) for t in terms | values}) != 1
                ):
                    continue
                if (guard and terms - values and values - terms) or (not guard and terms < values):
                    hits.add(case)
    return {
        "applications": summary["applications"],
        "issues": len(summary["rows"]),
        "early": len(starts),
        "matches": sorted(hits),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--native",
        type=Path,
        help="also rebuild the twenty calibrated pools and write the structural screen",
    )
    args = parser.parse_args()
    print(json.dumps([survey(False), survey(True)], indent=2))
    if args.native:
        from .expand import pin
        from .propagation import screen

        pin(args.native, screen(scoped=True))
