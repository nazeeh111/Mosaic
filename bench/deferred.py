"""Exhaustively audit delayed measurements against the complete empirical tables."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from mosaic.diagnosis import refine
from mosaic.workspace import digest

from .evidence import require
from .probes import NAMES
from .sources import DATA
from .study import atomic

ROOT = Path(__file__).resolve().parent / "results"


def replay(table, names, first):
    target = (1 << len(names)) - 1
    all_masks = list(table)
    skipped = {m: target ^ first for m, value in table.items() if m and not value & first}
    upper = {m: value | skipped.get(m, 0) for m, value in table.items()}
    require(
        [m for m in all_masks if upper[m] == target]
        == [m for m in all_masks if table[m] == target],
        "passing candidate changed",
    )
    n = len(table)
    initially = n - len(skipped)
    has_answer = target in table.values()
    requests = Counter()
    witness = core = None
    if not has_answer:
        while True:
            report, next_row = refine(upper, skipped, names, False, compact=False, match=False)
            if not next_row:
                break
            m, why = next_row
            requests[why] += 1
            require(m in skipped, "redundant recheck")
            skipped.pop(m)
            upper[m] = table[m]
        witness = report["witness"]
        expected = min(table, key=lambda i: (-table[i].bit_count(), i.bit_count(), i))
        require(expected == witness and witness not in skipped, "closest tree")
        core = sum(1 << names.index(x) for x in report["incompatible"])
        for m in table:
            require(core & ~upper[m], "missing counterexample")
        for name, m in report["drop_witnesses"].items():
            known = table[m] & ~skipped.get(m, 0)
            require((core ^ 1 << names.index(name)) & ~known == 0, "unmeasured deletion witness")
        minimum = min(
            k.bit_count() for k in range(1, target + 1) if all(k & ~v for v in table.values())
        )
        require(
            minimum == core.bit_count() and report["core_minimum_cardinality"], "nonminimum core"
        )
    full_second = initially if has_answer else n
    checked = sum(requests.values())
    return {
        "trees": n,
        "success": has_answer,
        "initial": initially,
        "witness_queries": requests["witness"],
        "core_queries": requests["core"],
        "full_late": n,
        "fail_fast_late": full_second,
        "certified_late": initially + checked,
        "full_calls": 2 * n,
        "fail_fast_calls": n + full_second,
        "repeated_prefix_calls": n + initially + 2 * checked,
        "certified_calls": n + initially + checked,
        "witness": witness,
        "core": core,
    }


def study():
    totals = Counter()
    by_case = {}
    by_outcome = {key: Counter() for key in ("solved", "unresolved")}
    for file in ("production", "transfer"):
        for line in (ROOT / (file + ".jsonl")).read_bytes().splitlines():
            episode = json.loads(line)
            case = episode["instance"].rsplit("-", 1)[1]
            names = NAMES[case]
            methods = episode["methods"]
            case_results = {}
            for name, m in methods.items():
                table = {i: episode["probes"][idx]["bits"] for i, idx in enumerate(m["trace"])}
                require(episode["probes"][m["trace"][0]]["tree"] == episode["base"], "missing base")
                outcomes = []
                for i in range(len(names)):
                    row = replay(table, names, 1 << i)
                    outcomes.append(row)
                    count = {
                        "runs": 1,
                        **{k: v for k, v in row.items() if k not in ("core", "witness", "success")},
                    }
                    totals.update(count)
                    by_outcome["solved" if row["success"] else "unresolved"].update(count)
                case_results[name] = {
                    "decisions": digest(outcomes),
                    "checks": len(outcomes),
                    "late": [o["certified_late"] for o in outcomes],
                }
            by_case[case] = case_results
    print(totals)
    print(by_outcome)
    atomic(DATA / "defer-replay.json", {"totals": totals, "strata": by_outcome, "by_case": by_case})


if __name__ == "__main__":
    study()
