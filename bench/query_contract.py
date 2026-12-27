"""Execute reviewed upstream tests and optionally check the 450 extra SQLite observations."""

import contextlib
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from bench.partial_driver import exercise
from mosaic.workspace import digest


def main():
    config, changes, dependencies = sys.argv[1:]
    request = json.loads(Path(config).read_bytes())
    ids = request.pop("ids")
    controls = request.pop("controls", None)
    request["dependencies"] = dependencies
    profile = json.loads(os.environ.get("MOSAIC_COVERAGE", "null"))
    if profile:
        if ids != profile["names"]:
            raise ValueError("different profile order")
        request["coverage"] = profile["paths"]
    subprocess.run(
        ["git", "apply", "--no-index", "--whitespace=nowarn", changes], timeout=120, check=True
    )
    with contextlib.redirect_stdout(sys.stderr):
        data = exercise(request)
    checks = data["passed"]
    if data["skipped"] or sorted(checks) != ids:
        raise ValueError("incomplete test session")
    if controls:
        from bench.check_projection import projection

        rows = json.loads(
            subprocess.check_output(
                [sys.executable, "-IB", HERE / "query_grid.py", "13406", Path.cwd(), dependencies],
                timeout=600,
            )
        )
        queries = {k: v for k, v in rows.items() if k.endswith("/query")}
        if len(rows) != 450 or len(queries) != 150:
            raise ValueError("missing observations")
        checks["projection"] = all(projection(*k.split("/")[:3]) == v for k, v in queries.items())
        checks["controls"] = digest({k: v for k, v in rows.items() if k not in queries}) == controls
    result = {"checks": checks, "hits": data["profile"]} if profile else checks
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
