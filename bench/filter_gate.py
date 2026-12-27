"""Standalone acceptance command. Reject exceptions and changes to known direct SQL results."""

import json
import subprocess
import sys
from pathlib import Path


def main():
    exercise, dependencies, control = sys.argv[1:]
    expected = json.loads(Path(control).read_bytes())
    try:
        rows = json.loads(
            subprocess.check_output(
                [sys.executable, "-IB", exercise, "14140", str(Path.cwd()), dependencies],
                timeout=600,
            )
        )
        keys = expected["direct"]
        if sorted(keys) != sorted(rows) or len(rows) != 48:
            raise ValueError("wrong fixtures")
        equal = True
        for k, row in rows.items():
            if sorted(row["results"]) != expected["methods"]:
                raise ValueError("wrong operation set")
            if (
                row["canonical"] is not True
                or row["direct"] != keys[k]
                or any(actual != keys[k] for actual in row["results"].values())
            ):
                equal = False
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError) as exc:
        print(str(exc)[-280:], file=sys.stderr)
        return 2
    return 0 if equal else 1


if __name__ == "__main__":
    raise SystemExit(main())
