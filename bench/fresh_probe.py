"""Expose just the named public checks to Mosaic."""

import json
import runpy
import sys
from contextlib import redirect_stdout

case, deps, module = sys.argv[1:]
with redirect_stdout(sys.stderr):
    result = runpy.run_path(module)["run"](case, deps)
print(json.dumps(result["checks"]))
