"""Run one original Requests or SymPy obligation in an isolated Python process."""

import sys
from pathlib import Path


def main():
    case, index, dependencies = sys.argv[1:]
    sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path.cwd()), dependencies]
    from probes import NAMES, checks

    if case not in ("1142", "5414", "14248"):
        return 2
    try:
        group = checks(case)
        if len(group) != len(NAMES[case]):
            return 2
        return 0 if group[int(index)]() else 1
    except Exception as exc:  # noqa: BLE001 - matches the original probe contract
        # The original contract includes loading the API. Every observed
        # outcome must also match the older independent complete table.
        print(type(exc).__name__, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
