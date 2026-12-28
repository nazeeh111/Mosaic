"""Screen sparse submitted diffs for two replacements with a shared location."""

from __future__ import annotations

import argparse
import itertools
import re
from collections import Counter, defaultdict
from pathlib import Path
from types import SimpleNamespace

from mosaic.edits import Edit, edits
from mosaic.projection import alignments

from .evidence import require, sha
from .recurrence import screen
from .verify_fresh import read_gz, write

HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+\d+(?:,(\d+))? @@")


def regions(text):
    """Use old-file line and character coordinates. Reject broken hunk counts."""
    path = None
    lines = iter(text.split("\n"))
    found = False
    for line in lines:
        if line.startswith("+++ b/"):
            path = line[6:].split("\t", 1)[0]
            continue
        if not line.startswith("@@ "):
            continue
        m = HUNK.match(line)
        require(path and m, "header")
        start, nold, nnew = (int(v or "1") for v in m.groups())
        start += int(nold == 0)
        block = start
        old = new = ""
        while nold or nnew:
            entry = next(lines, None)
            require(entry is not None and (not entry or entry[0] in " +-"), "hunk")
            if entry.startswith("-"):
                old += entry[1:] + "\n"
                nold -= 1
                start += 1
            elif entry.startswith("+"):
                new += entry[1:] + "\n"
                nnew -= 1
            else:
                if old or new:
                    yield path, block, old, new
                    old = new = ""
                start += 1
                block = start
                nold -= 1
                nnew -= 1
            require(nold >= 0 and nnew >= 0, "hunk")
            found = True
        if old or new:
            yield path, block, old, new
    require(found, "empty")


def describe(text):
    cells = set()
    for path, first, old, new in regions(text):
        for part in edits(path, old, new):
            line = first + old.count("\n", 0, part.start)
            column = part.start - old.rfind("\n", 0, part.start) - 1
            cells.add(((path, line, column, old[part.start : part.end]), part.text))
    return cells


def compare(cells):
    """Enumerate matching spans. Record separately when other edits disagree."""
    pairs = []
    for x, y in itertools.combinations(sorted(cells), 2):
        left, right = cells[x] - cells[y], cells[y] - cells[x]
        second = defaultdict(set)
        for site, v in right:
            if v:
                second[site].add(v)
        proposals = set()
        for site, u in sorted(left):
            if not u:
                continue
            for v in sorted(second.get(site, ())):
                path, _, _, before = site
                # Use the same bounded local exchange as the product.
                space = SimpleNamespace(
                    originals=[1, 2],
                    items={
                        n: Edit(path, 0, len(before), t) for n, t in enumerate(sorted((u, v)), 1)
                    },
                )
                for new, _ in alignments(space):
                    proposals.add(sha([site, new.text]))
        if proposals:
            pairs.append(
                {
                    "pair": [x, y],
                    "matched": len(left) == len(right) == 1,
                    "options": sorted(proposals),
                }
            )
    return pairs


def measure(wide):
    cases = defaultdict(dict)
    failures = Counter()

    def collect(case, key, text):
        try:
            cases[case][key] = describe(text)
        except ValueError as exc:
            failures[str(exc)] += 1

    study = screen(include_unconfirmed=wide, observe=collect)
    rows = {case: r for case in sorted(cases) if (r := compare(cases[case]))}
    return {
        "sources": study["sources"],
        "applications": study["applications"],
        "counts": study["counts"],
        "malformed": dict(failures),
        "described": sum(map(len, cases.values())),
        "rows": rows,
    }


def summarize(studies):
    for label, study in studies.items():
        print(label, study["applications"], study["described"], study["malformed"])
        for name in ("any", "matched"):
            kept = [
                (case, row)
                for case, entries in study["rows"].items()
                for row in entries
                if name == "any" or row["matched"]
            ]
            cases = sorted({c for c, _ in kept})
            print(name, len(kept), len(cases), Counter(c.rsplit("-", 1)[0] for c in cases))
            if name == "matched":
                print(" ".join(cases))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--record", type=Path)
    p.add_argument("--read", type=Path)
    args = p.parse_args()
    data = (
        read_gz(args.read)
        if args.read
        else {
            "applied": measure(False),
            "broader": measure(True),
        }
    )
    if args.record:
        write(args.record, data)
    summarize(data)


if __name__ == "__main__":
    main()
