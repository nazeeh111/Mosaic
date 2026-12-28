"""Accept only upstream success plus every reference observation in a fresh checkout."""

import json
import subprocess
import sys
from pathlib import Path

case, deps, reference, oracle, grid, *_inputs = sys.argv[1:]
sources = {
    "15103": ["django/template/defaultfilters.py", "django/utils/html.py"],
    "15809": ["sympy/functions/elementary/miscellaneous.py", "sympy/core/operations.py"],
}
root = Path.cwd()
args = [sys.executable, "-s", "-S", "-B"]
cmd = [*args, oracle, case, str(root), deps, *sources[case]]
report = json.loads(subprocess.run(cmd, check=True, capture_output=True).stdout)
expected = 4 if case == "15103" else 2
green = report["passed"] and report["executed"] == expected and not report["skipped"]
same = False
if green:
    grid_args = [*args, grid, case, str(root), deps, "grid"]
    cases = json.loads(subprocess.run(grid_args, check=True, capture_output=True).stdout)
    same = cases == json.loads(Path(reference).read_bytes())["data"]
print(json.dumps({"upstream": bool(green), "upstream_and_grid": same}))
