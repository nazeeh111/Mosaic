"""Revisit 14631 using a committed old regression as an additional obligation."""

from __future__ import annotations

import tempfile
from pathlib import Path

from mosaic.audit import audit
from mosaic.control import certify
from mosaic.engine import recover, verify
from mosaic.ledger import Ledger
from mosaic.workspace import digest, git

from .native import apply_bytes, checkout, python, read, run, upstream_diff
from .probes import NAMES
from .sources import CASES, DATA, build_pool, candidates, manifest, prepare, unpack
from .study import atomic


def main():
    case = "14631"
    lock = manifest()
    prepare(lock, case)
    pool = candidates(lock, [case])[case]
    out = Path(tempfile.mkdtemp(dir=DATA, prefix="forms-"))
    print("Trial", out, flush=True)
    original = out / "unmodified"
    unpack(case, original)
    base, inputs = build_pool(case, original, pool)
    if len(inputs) != 14:
        raise ValueError("different submissions")
    repo = out / "source"
    for name, body in base.items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body.encode())
    git(repo, "init", "-q", "-b", "main")
    git(repo, "add", ".")
    git(repo, "-c", "user.name=Test", "-c", "user.email=test@localhost", "commit", "-qm", case)
    command = str(Path(__file__).with_name("forms_check.py").resolve())

    def args(mode):
        return [python(case), "-I", "-B", command, mode, str(original), str(DATA / "deps")]

    spec = {
        "version": 1,
        "goal": "Share bound-field values and preserve hidden initial validation.",
        "paths": CASES[case],
        "timeout": 180,
        "epoch": lock["tasks"][case]["archive"],
    }
    public = {
        **spec,
        "probe": {"names": NAMES[case], "argv": args("issue")},
        "checks": {"unchanged regression": args("regression")},
    }
    gate = {**spec, "checks": {"hidden fields and timestamps": args("laws")}}
    with checkout(case, tests=False) as positive:
        apply_bytes(positive, upstream_diff(case, False))
        reference = read(positive, case)
    with Ledger(out / "control", repo, gate) as controls:
        if not verify(controls, reference)["passed"] or verify(controls, base)["passed"]:
            raise ValueError("invalid control")
    with Ledger(out / "task", repo, public) as log:
        if not verify(log, reference)["passed"]:
            raise ValueError("positive control rejected")
        for name, tree in inputs.items():
            log.record(name, "terminal", tree)
        result, folder = recover(log, budget=12, seed=378)
        path = folder / "report.json"
        audit(log, path)
        print(
            "Search", result["status"], result["first_hit"], result["attempts"], folder, flush=True
        )
        if not result.get("new_over_failed_pool"):
            raise ValueError("no new proposal")
        payload = (folder / "solution.patch").read_bytes()
        receipt = certify(log, path, gate)
        print(
            "Independent checks",
            receipt["passed"],
            "all failed",
            receipt["new_over_failed_pool"],
            flush=True,
        )
    checks = []
    for _ in range(2):
        with checkout(case, tests=True) as src:
            apply_bytes(src, payload)
            if digest(read(src, case)) != result["tree"]:
                raise ValueError("wrong candidate")
            checks.append(run(case, src, "oracle"))
    evidence = {
        "pool": pool,
        "report": digest(result),
        "receipt": receipt,
        "upstream": checks,
        "answer": result["tree"],
        "patch": digest(payload),
    }
    atomic(out / "grade.json", evidence)
    print("Upstream", [e.get("passed") for e in checks], flush=True)


if __name__ == "__main__":
    main()
