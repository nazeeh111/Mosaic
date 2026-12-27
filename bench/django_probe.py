"""Public command for the compact Django demonstration (Python standard library)."""

import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path.cwd()))


def launch(values):
    from django.db.backends.base.client import BaseDatabaseClient

    client = BaseDatabaseClient(SimpleNamespace(settings_dict={}))
    with (
        patch.dict("os.environ", {"EXISTING": "value"}, clear=True),
        patch.object(client, "settings_to_cmd_args_env", return_value=(["db"], values)),
        patch("subprocess.run") as run,
    ):
        client.runshell(["-v"])
        if run.call_count != 1 or not run.call_args.kwargs.get("check"):
            raise ValueError("missing or unchecked invocation")
        return run.call_args.kwargs["env"]


def pg(extra):
    from django.db.backends.postgresql.client import DatabaseClient

    return DatabaseClient.settings_to_cmd_args_env({"NAME": "local", **extra}, ["-V"])


def main():
    checks = {
        "inherit-empty": lambda: launch({}) is None,
        "inherit-none": lambda: launch(None) is None,
        "override": lambda: launch({"F": "1"}) == {"F": "1", "EXISTING": "value"},
        "omit-pg": lambda: pg({}) == (["psql", "local", "-V"], None),
        "pg-options": lambda: (
            pg({"PASSWORD": "p", "OPTIONS": {"sslmode": "require"}})[1]
            == {"PGPASSWORD": "p", "PGSSLMODE": "require"}
        ),
    }
    results = {}
    for name, check in checks.items():
        try:
            results[name] = bool(check())
        except Exception as exc:  # noqa: BLE001 - importing the edited module is part of the check
            print(name, type(exc).__name__, file=sys.stderr)
            results[name] = False
    print(json.dumps(results))


if __name__ == "__main__":
    main()
