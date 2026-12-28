"""Collect only structured rejected-keyword names from the frozen public check."""

from __future__ import annotations

import json
import keyword
import re
import runpy
import sys
from contextlib import redirect_stdout
from pathlib import Path


def rejected(message):
    match = re.fullmatch(
        r"([A-Za-z_]\w*)\(\) got an unexpected keyword argument '([A-Za-z_]\w*)'",
        message,
        re.ASCII,
    )
    if match and not any(keyword.iskeyword(name) for name in match.groups()):
        return match.groups()
    return None


def observe(driver, case, deps):
    observations = set()

    def trace(frame, event, arg):
        if frame.f_code.co_filename != str(driver):
            return None
        if event == "exception" and arg[0] is TypeError and (pair := rejected(str(arg[1]))):
            observations.add(pair)
        return trace

    with redirect_stdout(sys.stderr):
        check = runpy.run_path(str(driver))["run"]
        previous = sys.gettrace()
        sys.settrace(trace)
        try:
            result = check(case, deps)
        finally:
            sys.settrace(previous)
    return {**result, "unbound": sorted(observations)}


if __name__ == "__main__":
    print(json.dumps(observe(Path(__file__).with_name("fresh_checks.py"), *sys.argv[1:])))
