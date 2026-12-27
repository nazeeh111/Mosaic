"""A separate post hoc search after the first Django forms patch passed 120 tests.

Only one new file-default example is visible to search. Keep the first
proposal in the new pool and independently assess all its competitors.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import sys
import tempfile
from pathlib import Path


def check(mode, original, deps):
    sys.path[:0] = [
        str(Path(__file__).resolve().parent),
        str(original),
        str(original / "tests"),
        str(deps),
    ]
    import forms_audit
    import forms_check
    import probes

    sys.meta_path.insert(0, forms_check.Candidate())
    try:
        probes.django_setup()
        if mode == "example":
            return forms_audit.file_defaults(False, False)[2:] == [True, 1, True]
        from django import forms
        from django.core.files.uploadedfile import SimpleUploadedFile

        def verify(disabled, required):
            created = []

            def next_file():
                upload = SimpleUploadedFile(f"upload-{len(created)}.bin", b"record")
                created.append(upload)
                return upload

            class Sample(forms.Form):
                datafile = forms.FileField(required=required, disabled=disabled, initial=next_file)

            form = Sample({}, prefix="record")
            field = form["datafile"]
            initial = field.initial
            form.full_clean()
            form.full_clean()
            return (
                form.is_valid() and len(created) == 1 and form.cleaned_data["datafile"] is initial
            )

        results = list(forms_check.laws()) + [
            verify(True, True),
            verify(False, True),
            verify(True, False),
        ]
        return len(results) == 18 and all(results)
    except (ImportError, SyntaxError, NameError, AttributeError, TypeError, ValueError):
        return False


def run(folder):
    from mosaic.audit import audit
    from mosaic.control import certify
    from mosaic.engine import recover, verify
    from mosaic.ledger import Ledger
    from mosaic.workspace import digest

    from .native import apply_bytes, checkout, python, read, upstream_diff
    from .sources import DATA
    from .study import atomic

    evidence = json.loads((folder / "grade.json").read_text())
    review = json.loads((folder / "full-module.json").read_text())
    if (
        not evidence["receipt"]["passed"]
        or evidence["answer"] != review["proposal"]["tree"]
        or review["proposal"]["files"] == review["upstream"]["files"]
    ):
        raise ValueError("a reproduced discrepancy is required")
    case = "14631"
    with Ledger(folder / "task") as prior:
        spec = prior.ws.spec
        report = prior.state / "results" / evidence["report"][:20] / "report.json"
        payload = report.with_name("solution.patch").read_bytes()
        if (
            digest(json.loads(report.read_bytes())) != evidence["report"]
            or digest(payload) != evidence["patch"]
        ):
            raise ValueError("prior identity mismatch")
        tree = prior.ws.apply(payload)
        snapshots = prior.export()

    def command(mode):
        return [
            python(case),
            "-I",
            "-B",
            str(Path(__file__).resolve()),
            "--mode",
            mode,
            str(folder / "unmodified"),
            str(DATA / "deps"),
        ]

    public = {**spec, "checks": {**spec["checks"], "file default": command("example")}}
    gate = {k: spec[k] for k in ("version", "goal", "paths", "timeout", "epoch")}
    gate["checks"] = {"repeat validation": command("heldout")}
    out = Path(tempfile.mkdtemp(dir=DATA, prefix="uploads-"))
    print("Directory", out, flush=True)
    with checkout(case, tests=False) as src:
        apply_bytes(src, upstream_diff(case, False))
        positive = read(src, case)
    with Ledger(out / "control", folder / "source", gate) as calibration:
        if (
            verify(calibration, calibration.ws.base)["passed"]
            or not verify(calibration, positive)["passed"]
        ):
            raise ValueError("acceptance control mismatch")
    with Ledger(out / "task", folder / "source", public) as log:
        if log.ingest(snapshots, "previous", retest=True) != 14:
            raise ValueError("input pool changed")
        log.record("first-repair", "file-discrepancy", tree)
        result, path = recover(log, budget=12, seed=378)
        audit(log, path / "report.json")
        print("Search", result["status"], result["first_hit"], result["attempts"], path, flush=True)
        if not result.get("new_over_failed_pool"):
            raise ValueError("no new proposal")
        receipt = certify(log, path / "report.json", gate)
        atomic(out / "receipt.json", receipt)
        print("Gate", receipt["passed"], receipt["new_over_failed_pool"], flush=True)
    from .forms_audit import compare

    for i in range(2):
        compare(path / "solution.patch", out / f"full-module-{i}.json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("example", "heldout"))
    parser.add_argument("prior", type=Path)
    parser.add_argument("deps", type=Path, nargs="?")
    args = parser.parse_args()
    if args.mode:
        with contextlib.redirect_stdout(io.StringIO()):
            ok = check(args.mode, args.prior, args.deps)
        raise SystemExit(0 if ok else 1)
    run(args.prior.resolve())
