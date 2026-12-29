"""Observe one Django case in the current source tree, without scoring it."""

# Preserve the separate author’s Python syntax tree.
# ruff: noqa: I001, C408
import argparse
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock, patch


def commands():
    from django.core.management import call_command
    from django.core.management.base import BaseCommand, CommandError, SystemCheckError

    class Publish(BaseCommand):
        requires_migrations_checks = True

        def add_arguments(self, parser):
            parser.add_argument("target")
            parser.add_argument("--skip-cache", action="store_true")

        def check(self, **kwargs):
            events.append("system")

        def check_migrations(self):
            events.append("migrations")

        def handle(self, **options):
            events.append("handle")
            observed["options"] = {
                k: options[k]
                for k in ("target", "skip_cache", "skip_checks", "omit_validation")
                if k in options
            }

    class Blocked(Publish):
        def check(self, **kwargs):
            super().check(**kwargs)
            raise SystemCheckError("Demo system check failed.")

    class Manual(Publish):
        requires_system_checks = False

    class AppFlag(Manual):
        def add_arguments(self, parser):
            super().add_arguments(parser)
            parser.add_argument("--skip-checks", dest="omit_validation", action="store_true")

    class ExistingFlag(Publish):
        def add_arguments(self, parser):
            super().add_arguments(parser)
            parser.add_argument("--skip-checks", action="store_true")

    def invoke(command, *args, api=False):
        nonlocal events, observed
        events = []
        observed = {"events": events}
        err = io.StringIO()
        with redirect_stderr(err), redirect_stdout(io.StringIO()):
            try:
                if api:
                    call_command(command(), *args, skip_checks=True)
                else:
                    command().run_from_argv(["manage.py", "publish", *args])
                observed["outcome"] = "returned"
            except SystemExit as exc:
                observed["outcome"] = "exit"
                observed["code"] = exc.code
            except (argparse.ArgumentError, CommandError, TypeError) as exc:
                observed["outcome"] = type(exc).__name__
                observed["error"] = str(exc)
        if err.getvalue().strip():
            observed["stderr_last_line"] = err.getvalue().strip().splitlines()[-1]
        return observed

    events, observed = [], {}
    return {
        "custom_options": invoke(Publish, "demo", "--skip-cache"),
        "both_flags": invoke(Publish, "--skip-checks", "demo", "--skip-cache"),
        "literal_target": invoke(Publish, "--", "--skip-checks"),
        "blocking_check": invoke(Blocked, "demo"),
        "skip_blocking_check": invoke(Blocked, "demo", "--skip-checks"),
        "no_automatic_checks": invoke(Manual, "demo", "--skip-checks"),
        "manual_api": invoke(Manual, "demo", api=True),
        "application_owned_flag": invoke(AppFlag, "demo", "--skip-checks"),
        "preexisting_stealth_flag": invoke(ExistingFlag, "demo", "--skip-checks"),
    }


def dbshell():
    from django.db.backends.postgresql.client import DatabaseClient

    def changed(before, after):
        return sorted(k for k in before.keys() | after.keys() if before.get(k) != after.get(k))

    def run(options, status=0):
        before = dict(os.environ)
        handler = signal.getsignal(signal.SIGINT)
        params = dict(database="demo", host="demo.invalid", **options)
        original = params.copy()
        connection = SimpleNamespace(
            get_connection_params=lambda: params,
            settings_dict={
                "NAME": "demo",
                "HOST": "demo.invalid",
                "OPTIONS": options.copy(),
            },
        )
        launches = []
        observed = {"launches": launches}

        def launch(args, **kwargs):
            child = kwargs.get("env")
            if child is None:
                child = os.environ
            launches.append(
                {
                    "argv": args,
                    "env": dict(child),
                    "parent_changes": changed(before, os.environ),
                    "sigint_ignored": signal.getsignal(signal.SIGINT) == signal.SIG_IGN,
                }
            )
            process = MagicMock(args=args, returncode=status)
            process.__enter__.return_value = process
            process.communicate.return_value = (None, None)
            process.poll.return_value = process.wait.return_value = status
            return process

        try:
            with patch.object(subprocess, "Popen", side_effect=launch):
                DatabaseClient(connection).runshell()
            observed["outcome"] = "returned"
        except subprocess.CalledProcessError as exc:
            observed.update(outcome="CalledProcessError", code=exc.returncode)
        finally:
            observed.update(
                parent_changes=changed(before, os.environ),
                input_changes=changed(original, params),
                sigint_restored=signal.getsignal(signal.SIGINT) == handler,
            )
            signal.signal(signal.SIGINT, handler)
        return observed

    # Run in sequence to expose any state left for the next dbshell command.
    os.environ.update(
        PGSSLMODE="require",
        PGSSLCERT="inherited.crt",
        PGSSLKEY="inherited.key",
        PGSSLROOTCERT="inherited-ca.crt",
        PROBE="preserve",
    )
    full = dict(
        sslmode="verify-full",
        sslcert="demo dir/client.crt",
        sslkey="demo dir/client.key",
        sslrootcert="demo dir/ca.crt",
    )
    return {
        "overrides": run(full),
        "following_default": run({}),
        "key_only": run({"sslkey": "other.key"}),
        "blank_options": run({"sslkey": "", "sslcert": ""}),
        "failed_shell": run(full, status=3),
        "after_failure": run({}),
    }


def forbid_external(event, args):
    if event in (
        "subprocess.Popen",
        "os.system",
        "os.exec",
        "os.posix_spawn",
        "os.fork",
        "os.forkpty",
        "os.spawn",
        "socket.connect",
    ):
        raise RuntimeError("Unexpected external operation: " + event)


def main(case, deps):
    root = Path.cwd()
    if not (root / "django" / "__init__.py").is_file() or not Path(deps).is_dir():
        raise FileNotFoundError("Expected Django source and dependency directories")
    sys.path[:0] = [str(root), deps]
    sys.addaudithook(forbid_external)
    with patch.dict(os.environ, {}, clear=True):
        # Suppress Django's development version lookup via git.
        with patch.object(subprocess, "Popen") as git:
            git.return_value.communicate.return_value = ("", "")
            import django
        from django.conf import settings

        settings.configure(
            SECRET_KEY="demo",
            USE_I18N=False,
            INSTALLED_APPS=[],
            DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
        )
        django.setup()
        scenarios = {"11239": dbshell, "11292": commands}[case]()
    print(json.dumps({"scenarios": scenarios}, sort_keys=True))


if __name__ == "__main__":
    main(*sys.argv[1:])
