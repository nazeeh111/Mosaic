"""Compare every closed quantum nominee with the same 266 historical observations."""

from __future__ import annotations

import argparse
from pathlib import Path

from .challenge import SCRIPT, execute
from .evidence import read, require, sha
from .factor_study import PUBLIC, combine, setup
from .native import apply_bytes, checkout, upstream_diff
from .promotion_search import pinned
from .relation_study import spent, timer
from .study import atomic, patch
from .verify_factors import unpack
from .verify_fresh import read_gz

CASE = "19783"
SEAL = "7d96afe168eefd643fa8974de4226938632e502d95beecdbde0109b966d2b8ea"


def run(folder, public):
    start = timer()
    record = read_gz(public)[CASE]
    require(sha(record) == SEAL, "unrecognized decisions")
    pin, table, points = unpack(CASE, record)
    out = folder / CASE
    base, columns, info = setup(CASE, out / "review", False)
    require(pin == info, "source drift")
    winners = [p for p in points if table[p]["bits"] == 15]
    require(len(winners) == 15, "changed nominations")
    cases = [("reference", None), ("base", points[0])]
    cases.extend((f"{table[p]['tree']}-{trial}", p) for trial in range(2) for p in winners)
    path = out / "panel"
    path.mkdir(exist_ok=True)
    pinned(path / "pin.json", {"public": SEAL, "observer": sha(SCRIPT.read_bytes())})
    if not (path / "setup.json").exists():
        atomic(path / "setup.json", spent(start))
    for label, point in cases:
        dest = path / (label + ".json")
        if not dest.exists():
            start = timer()
            with checkout(CASE, tests=False) as root:

                def current():
                    return {p: (root / p).read_bytes().decode() for p in base}

                require(current() == base, "different checkout")
                if point is None:
                    diff = upstream_diff(CASE, False)
                else:
                    diff = patch(base, combine(columns, point))
                    require(sha(diff) == table[point]["patch"], "changed patch")
                if diff:
                    apply_bytes(root, diff)
                key = sha(current())
                require(point is None or key == table[point]["tree"], "unexpected tree")
                values, bill = execute(CASE, root)
                require(sha(current()) == key and len(values) == 266, "unexpected comparison")
            atomic(
                dest,
                {
                    "tree": key,
                    "patch": sha(diff),
                    "calls": [[a, b, sha(c)] for a, b, c in values],
                    "execution": bill,
                    "charge": spent(start),
                },
            )
        row = read(dest)
        control = read(path / "reference.json")
        require(all(k == "value" for _, k, _ in control["calls"]), "reference error")
        print(
            label[:10],
            sum(a != b for a, b in zip(row["calls"], control["calls"], strict=True)),
            round(row["charge"]["seconds"], 2),
            flush=True,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--public", type=Path, default=PUBLIC)
    args = parser.parse_args()
    run(args.folder.resolve(), args.public.resolve())
