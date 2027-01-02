"""Compare source transplants with and without one profile of the regression."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile

from mosaic.cuts import request, select
from mosaic.restoration import plan, propose, static

from .collective_runtime import clock, spent
from .evidence import ROOT, sha
from .pcrr_search import BUDGET, main


def trace(root, common, tree, options):
    python = (
        "MOSAIC_LEGACY_PYTHON" if common["case"].startswith("sympy__") else "MOSAIC_BENCH_PYTHON"
    )
    begin = clock()
    with tempfile.TemporaryDirectory(prefix="pcrr-profile-") as tmp:
        try:
            cmd = [os.environ[python], "-I", "-B", str(ROOT / "pcrr_trace.py")]
            proc = subprocess.run(
                cmd,
                input=json.dumps({**common, "tree": tree, **options}).encode(),
                cwd=root,
                timeout=600,
                capture_output=True,
                check=False,
                env={
                    "HOME": tmp,
                    "TMPDIR": tmp,
                    "PATH": os.defpath,
                    "TZ": "UTC",
                    "LANG": "en_US.UTF-8",
                },
            )
        except subprocess.TimeoutExpired:
            return {"time": spent(begin), "error": "timeout"}
        if proc.returncode:
            return {"time": spent(begin), "error": proc.stderr.decode(errors="replace")[-3000:]}
        return {**json.loads(proc.stdout), "time": spent(begin)}


def test(session, method):
    versions, sites, programs = plan(session.base, session.donor)
    info = {"sites": len(sites)}

    def choices():
        spec = request(sites)
        if any(spec):
            version = sha(
                [
                    sha((ROOT / "pcrr_trace.py").read_bytes()),
                    sha((ROOT.parent / "mosaic/context_probe.py").read_bytes()),
                ]
            )
            row, r = session.measure(
                session.donor, "profile", profile={"coverage": spec}, version=version, execute=trace
            )
            if row["passed"] != session.controls[session.b]:
                info["profile"] = "inconsistent"
                return
            options, result = select(sites, r["profile"], row["passed"], session.names)
            info.update(profile=sha(r["profile"]), **result)
            yield from options
        else:
            yield from static(sites)

    for tree, why in propose(versions, sites, choices(), programs):
        session.query(tree, why)
        if session.answer or len(session.used) == BUDGET:
            break
    session.skips.extend(programs.skipped)
    return {**info, "duplicates": programs.duplicates}


if __name__ == "__main__":
    main(("cuts",), test)
