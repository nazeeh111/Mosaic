"""Distinguish commands that replace the framework hook with their own parser options."""

import contextlib
import io
import json
import os
import runpy
import sys
from unittest.mock import patch


def regression(deps):
    sys.path[:0] = [os.getcwd(), deps]
    with patch.dict(os.environ, PATH=""):
        import django
    from django.conf import settings

    settings.configure(SECRET_KEY="test-only", USE_I18N=False, INSTALLED_APPS=[])
    django.setup()
    from django.core.management.base import BaseCommand

    seen = []

    class Extension(BaseCommand):
        def add_arguments(self, parser):
            parser.add_argument("--format", default="plain")

        def check(self, **kwargs):
            seen.append("checked")

        def handle(self, **kwargs):
            seen.append(kwargs["format"])

    with contextlib.redirect_stderr(io.StringIO()):
        try:
            Extension().run_from_argv(["manage.py", "report", "--skip-checks", "--format", "wide"])
        except SystemExit as err:
            if err.code == 2:
                return False
            raise
    return seen == ["wide"]


def main(mode, deps, driver=None):
    if mode == "public":
        sys.argv[1:] = ["11292", deps]
        with contextlib.redirect_stdout(io.StringIO()) as capture:
            runpy.run_path(driver, run_name="__main__")
        print(json.dumps(json.loads(capture.getvalue())["checks"]))
        return 0
    if mode == "override":
        return int(not regression(deps))
    raise ValueError("invalid mode")


if __name__ == "__main__":
    try:
        status = main(*sys.argv[1:])
    except Exception:  # noqa: BLE001 - reserve exit 1 for measured regressions
        import traceback

        traceback.print_exc()
        status = 2
    raise SystemExit(status)
