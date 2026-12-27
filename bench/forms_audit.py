"""Check a Django 14631 proposal against the complete upstream forms test module.

Also check that a callable default is evaluated once when a file field is
accessed before validation. Report test names, skips and file observations
separately. Run in a fresh process for each version.
"""

from __future__ import annotations

import argparse
import contextlib
import importlib
import io
import json
import os
import subprocess
import sys
import time
import unittest
from pathlib import Path


def file_defaults(disabled, required):
    from django import forms
    from django.core.files.uploadedfile import SimpleUploadedFile

    calls = []

    def initial():
        calls.append(1)
        return SimpleUploadedFile(f"file{len(calls)}.txt", b"sample")

    class Attachment(forms.Form):
        file = forms.FileField(initial=initial, required=required, disabled=disabled)

    form = Attachment({})
    seen = form["file"].initial
    valid = form.is_valid()
    return [disabled, required, valid, len(calls), valid and form.cleaned_data["file"] is seen]


def examine(root, deps):
    sys.path[:0] = [str(root), str(root / "tests"), str(deps)]
    import django
    from django.conf import settings

    settings.configure(
        DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
        TIME_ZONE="UTC",
        USE_TZ=False,
        USE_L10N=False,
        LANGUAGE_CODE="en-us",
        SECRET_KEY="fixture",
        INSTALLED_APPS=[],
        TEMPLATES=[
            {"BACKEND": "django.template.backends.django.DjangoTemplates", "APP_DIRS": True}
        ],
    )
    django.setup()
    module = importlib.import_module("forms_tests.tests.test_forms")
    suite = unittest.defaultTestLoader.loadTestsFromModule(module)
    result = unittest.TestResult()
    suite.run(result)
    return {
        "executed": result.testsRun - len(result.skipped),
        "skipped": len(result.skipped),
        "errors": [t.id() for t, _ in result.errors],
        "failed": [t.id() for t, _ in result.failures],
        "examples": [log[-500:] for _, log in (result.failures + result.errors)[:2]],
        "files": [file_defaults(a, b) for a in (False, True) for b in (False, True)],
    }


def compare(artifact, out):
    from mosaic.workspace import digest

    from .native import apply_bytes, checkout, python, read, upstream_diff
    from .sources import DATA, manifest, prepare
    from .study import atomic

    case = "14631"
    prepare(manifest(), case)
    proposal = artifact.read_bytes()
    results = {}
    for name, edit in [
        ("base", b""),
        ("upstream", upstream_diff(case, False)),
        ("proposal", proposal),
    ]:
        with checkout(case, tests=True) as root:
            if edit:
                apply_bytes(root, edit)
            tree = digest(read(root, case))
            start = time.perf_counter()
            child = subprocess.run(
                [
                    python(case),
                    "-I",
                    "-B",
                    str(Path(__file__).resolve()),
                    "--test",
                    str(root),
                    str(DATA / "deps"),
                ],
                cwd=root,
                timeout=300,
                capture_output=True,
                env={"PATH": os.defpath, "HOME": str(root), "LC_ALL": "C", "TZ": "UTC"},
                check=False,
            )
            if child.returncode:
                raise ValueError(child.stderr[-800:])
            obs = json.loads(child.stdout)
            if tree != digest(read(root, case)):
                raise ValueError("source changed")
            results[name] = {
                "tree": tree,
                "patch": digest(edit),
                "seconds": time.perf_counter() - start,
                **obs,
            }
            print(
                name,
                tree[:10],
                obs["executed"],
                obs["skipped"],
                len(obs["errors"]),
                len(obs["failed"]),
                obs["files"],
                flush=True,
            )
    atomic(out, results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--test", action="store_true")
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    opts = parser.parse_args()
    if opts.test:
        with contextlib.redirect_stdout(io.StringIO()):
            report = examine(opts.source, opts.out)
        print(json.dumps(report))
    else:
        compare(opts.source, opts.out)
