"""Post-selection challenges. Promote two counterexamples, then verify the handoff."""

from __future__ import annotations

import itertools
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from mosaic.adapters import import_trace
from mosaic.audit import audit
from mosaic.control import certify, resume_point
from mosaic.edits import Space
from mosaic.engine import recover, verify
from mosaic.execution import evaluate
from mosaic.ledger import Ledger
from mosaic.workspace import digest, git

from .cross_language import HISTORY, load
from .languages import CASES, FIXTURES, ROOT, config, exe, launch
from .study import atomic

RUBY = "rubocop__rubocop-13560"
FLUENT = "fluent__fluentd-3641"


def command(mode, path):
    return [exe("ruby"), "--disable-gems", str(FIXTURES / "edge.rb"), mode, path]


def endpoints(folder):
    base, trees, positive, episode = load(FLUENT)
    rows = {}
    for name, tree in {
        "base": base,
        "terminal": trees[episode["terminal"]],
        "reference": positive,
    }.items():
        path = folder / "rpc.rb"
        path.write_bytes(next(iter(tree.values())).encode())
        run = launch(folder, *command("invalid", str(path)))
        if run.returncode:
            raise ValueError(run.stderr[-600:])
        rows[name] = json.loads(run.stdout)
    if rows["reference"] != [True, True] or rows["base"] == rows["reference"]:
        raise ValueError("endpoint fixture failed calibration")
    return rows


def trial():
    out = Path(tempfile.mkdtemp(prefix="challenge-", dir=ROOT))
    print("Trial", out, flush=True)
    invalid = endpoints(out)
    print("Invalid endpoint checks", invalid, flush=True)
    base, trees, positive, episode = load(RUBY)
    (path,) = base
    common = {
        "version": 1,
        "paths": [path],
        "timeout": 120,
        "goal": "Leave NUL alone in an ordinary file. Flag it when the same file also uses /dev/null.",
    }
    initial = {**common, "probe": {"names": CASES[RUBY], "argv": command("probe", path)}}
    extra = {
        "ignore NUL alone": command("alone", path),
        "flag NUL with a Unix device": command("together", path),
    }
    gate = {**common, "checks": extra}
    repo = out / "base"
    src = repo / path
    src.parent.mkdir(parents=True)
    src.write_bytes(base[path].encode())
    git(repo, "init", "-q", "-b", "main")
    git(repo, "add", ".")
    git(repo, "-c", "user.name=Test", "-c", "user.email=test@localhost", "commit", "-qm", RUBY)
    with Ledger(out / "negative", repo, gate) as test:
        if verify(test, base)["passed"] or not verify(test, positive)["passed"]:
            raise ValueError("rubocop controls failed")
    with Ledger(out / "source", repo, initial) as parent:
        import_trace(
            parent, "gemini", ROOT / config()[RUBY]["trajectory"], usd=episode["reported_usd"]
        )
        if {s["tree"] for s in parent.snapshots()} != trees.keys():
            raise ValueError("inputs changed")
        first, loc = recover(parent, budget=12, seed=378)
        if not first.get("tree") or first["tree"] not in trees:
            raise ValueError("expected a passing original")
        receipt = certify(parent, loc / "report.json", gate)
        if receipt["passed"] or any(s["error"] for s in receipt["confirmations"]):
            raise ValueError("expected a genuine counterexample")
    atomic(out / "extra.json", extra)
    step = subprocess.run(
        [
            sys.executable,
            "-B",
            "-m",
            "mosaic",
            "--state",
            out / "source",
            "extend",
            loc / "report.json",
            "--checks",
            out / "extra.json",
            "--to",
            out / "revised",
        ],
        cwd=FIXTURES.parents[1],
        timeout=300,
        capture_output=True,
        check=True,
    )
    transition = json.loads(step.stdout)
    if transition["source"] != digest(first):
        raise ValueError("wrong parent")
    print("Transferred", transition["inherited_rejections"], "rejections", flush=True)
    finish(out, invalid, positive, first, transition)


def finish(out, invalid, positive, first, transition):
    with Ledger(out / "revised") as current:
        if not verify(current, positive)["passed"]:
            raise ValueError("reference failed strengthened task")
        result, folder = recover(current, budget=64, seed=378, reuse=True)
        audit(current, folder / "report.json")
        print("Revised", result["status"], folder, flush=True)
        if result["status"] != "exhausted":
            raise ValueError("finite search did not establish exhaustion")
        tree, card = resume_point(current, folder / "next.json")
        if digest(tree) != result["tree"] or card["scope"] != "enumerated":
            raise ValueError("handoff identity lost")
        observations = {}
        for row in result["trace"]:
            observations[row["tree"]] = row["checks"]
        for check, mask in card["drop_witnesses"].items():
            record = next(r for r in result["trace"] if r["mask"] == mask)
            if not all(
                observations[record["tree"]].get(n) for n in card["incompatible"] if n != check
            ):
                raise ValueError("invalid witness for missing behavior")
        # Independently complete the entire table without consulting the
        # cache, then check the core by brute force over every smaller size.
        unique = dict.fromkeys(s["tree"] for s in current.snapshots())
        space = Space(current.ws.base, [current.tree(k) for k in unique])
        masks, complete = space.universe()
        if not complete or len(masks) != result["universe"]:
            raise ValueError("unexpected domain")
        full = {}
        for mask in masks:
            version = space.render(mask)
            key = digest(version)
            trial = evaluate(current.ws, version)
            if (
                trial["error"]
                or len(trial["checks"]) != len(current.ws.names)
                or not observations[key].items() <= trial["checks"].items()
            ):
                raise ValueError("eager check did not confirm partial evidence")
            full[key] = trial["checks"]
        size = len(card["incompatible"])

        def possible(group):
            return any(all(row[n] for n in group) for row in full.values())

        if (
            possible(card["incompatible"])
            or not all(
                possible(g)
                for n in range(size)
                for g in itertools.combinations(current.ws.names, n)
            )
            or max(sum(v.values()) for v in full.values()) != len(card["preserve"])
        ):
            raise ValueError("invalid minimum claim")
        record = {
            "invalid_endpoints": invalid,
            "input": RUBY,
            "complete_table": full,
            "original": first["tree"],
            "answer": result["tree"],
            "source_report": transition["source"],
            "status": result["status"],
            "cost": result["cost"],
            "observations": observations,
            "trace": [[q["mask"], q["tree"], q["role"]] for q in result["trace"]],
            "report": digest(result),
            "universe": result["universe"],
            "residual": result["residual"],
            "reference": digest(positive),
            "input_snapshots": json.loads(HISTORY.read_bytes())["cases"][RUBY]["states"],
        }
        atomic(out / "evidence.json", record)
        print("Residual", record["residual"], flush=True)


if __name__ == "__main__":
    trial()
