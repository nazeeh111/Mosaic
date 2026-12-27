"""A diagnostic on every screened multi-state SymPy trace with new trees."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from mosaic.adapters import _mini
from mosaic.edits import Space
from mosaic.workspace import digest

from .native import apply_bytes, checkout, read, run, upstream_diff
from .probes import NAMES
from .screen import SCREEN, files
from .sources import CASES, DATA, apply, prepare, source
from .study import Measurements, atomic
from .traces import PUBLIC


def run_case(case):
    lock = json.loads(SCREEN.read_text())
    meta = lock["revisions"][case]
    name = meta["id"]
    prepare({"tasks": lock["revisions"]}, case)
    raw = source(
        f"{PUBLIC}/trajs/{name}.traj.json",
        lock["traces"][name]["trace"],
        DATA / "new" / f"{case}.traj.json",
    )
    record = json.loads(raw)
    paths = files(record["info"]["submission"])
    if not name.startswith("sympy__") or len(paths) != 1:
        raise ValueError("unexpected case")
    CASES[case] = paths
    folder = DATA / "recent" / case
    folder.mkdir(exist_ok=True, parents=True)
    controls = {}
    identity = digest(
        [
            meta,
            lock["traces"][name],
            {p.name: digest(p.read_bytes()) for p in Path(__file__).parent.glob("*.py")},
        ]
    )
    pin = folder / "id"
    if pin.exists() and pin.read_text() != identity:
        raise ValueError("experiment changed, use a new folder")
    pin.write_text(identity)
    for stage in ("probe", "oracle"):
        with checkout(case, tests=stage == "oracle") as root:
            base = read(root, case)
            neg = run(case, root, stage)
            apply_bytes(root, upstream_diff(case, False))
            pos = run(case, root, stage)
            controls[stage] = {"negative": neg, "positive": pos}
            print(
                case,
                stage,
                neg.get("bits", neg.get("passed")),
                pos.get("bits", pos.get("passed")),
                flush=True,
            )
            atomic(folder / "controls.json", controls)
    p, o = controls["probe"], controls["oracle"]
    if not (
        p["positive"].get("bits") == (1 << len(NAMES[case])) - 1
        and p["negative"].get("bits") is not None
        and not p["negative"]["errors"].get("load")
        and p["negative"]["bits"] != p["positive"]["bits"]
        and o["positive"].get("passed")
        and o["negative"].get("passed") is False
        and o["negative"]["executed"]
    ):
        raise ValueError("control failure")
    variants, _ = _mini(record, paths)
    inputs = {
        label: apply(base, text)
        for label, text in variants
        if text and set(files(text)) <= set(paths)
    }
    measures = Measurements(case, folder)
    measures.base = base
    distinct = list({digest(v): v for v in inputs.values()}.values())
    space = Space(base, distinct)
    with checkout(case, tests=False) as root:
        search = measures.search(
            root, {str(i): v for i, v in enumerate(distinct)}, "adaptive", 12, 378
        )
        print(case, search["status"], search["attempts"], flush=True)
        atomic(folder / "sealed.json", search)
    failed = measures.audit(inputs, [search])
    universe, complete = space.universe()
    if not complete:
        raise ValueError("not an exhaustive screen")
    with checkout(case, tests=True) as root:
        for m in universe:
            measures.observe(root, space.render(m), "oracle")
    passed = [key for key, r in measures.tests.items() if r["passed"]]
    atomic(
        folder / "results.json",
        {
            "case": case,
            "identity": identity,
            "controls": controls,
            "search": search,
            "input_trees": {label: digest(t) for label, t in inputs.items()},
            "failed_all": failed,
            "tests": measures.tests,
            "probes": measures.probes,
            "passing": passed,
        },
    )
    print(
        case, "oracle", len(passed), len(measures.tests), "accepted", search["accepted"], flush=True
    )


if __name__ == "__main__":
    for k in sys.argv[1:] or ("18211", "13798", "15875"):
        run_case(k)
