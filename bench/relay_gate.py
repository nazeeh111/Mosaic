"""Independent behavioral checks for two database shell clients. No Mosaic imports."""

import itertools
import os
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch


def verify():
    sys.path.insert(0, str(Path.cwd()))
    from django.db.backends.base.client import BaseDatabaseClient
    from django.db.backends.postgresql.client import DatabaseClient

    outer = SimpleNamespace(settings_dict={})
    for env, override in itertools.product(
        [{}, {"LANG": "C"}, {"LANG": "en", "OTHER": "another"}],
        [None, {}, {"LANG": "en_US"}, {"NEW": "new", "OTHER": "replaced"}],
    ):
        test = BaseDatabaseClient(outer)
        cmd = ["sample", "-n"]
        test.settings_to_cmd_args_env = Mock(return_value=(cmd, override))
        with patch.dict(os.environ, env, clear=True), patch("subprocess.run") as run:
            test.runshell([])
            run.assert_called_once_with(
                cmd, check=True, env=({**env, **override} if override else None)
            )

    keys = ("service", "sslmode", "sslrootcert", "sslcert", "sslkey", "passfile")
    for selected in itertools.product((True, False), repeat=6):
        options = {k: k + "-value" for k, active in zip(keys, selected, strict=True) if active}
        for password, user in itertools.product((None, "", "example"), ("", "reader")):
            config = {
                "OPTIONS": options.copy(),
                "NAME": "testing",
                "USER": user,
                "PASSWORD": password,
                "PORT": 1234,
                "HOST": "localhost",
            }
            args, env = DatabaseClient.settings_to_cmd_args_env(config, ["-c", "select 1"])
            expected = {("PG" + key.upper()): value for key, value in options.items()}
            if password:
                expected["PGPASSWORD"] = password
            want = (
                ["psql"]
                + (["-U", user] if user else [])
                + ["-h", "localhost", "-p", "1234", "testing", "-c", "select 1"]
            )
            if args != want or env != (expected or None):
                raise AssertionError((args, env, want, expected))


if __name__ == "__main__":
    try:
        verify()
    except (AssertionError, TypeError, ValueError, KeyError, AttributeError) as err:
        print(str(err)[:512], file=sys.stderr)
        raise SystemExit(1) from None
    print("396 checks passed")
