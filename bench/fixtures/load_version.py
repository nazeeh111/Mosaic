"""Load a candidate module in a pinned historical SymPy source distribution."""

import importlib.util
import os
import runpy
import sys
from pathlib import Path

TARGET = "sympy.sets.conditionset"
PATH = Path("sympy/sets/conditionset.py").resolve()


class Override:
    @staticmethod
    def find_spec(fullname, path, target=None):
        if fullname == TARGET:
            return importlib.util.spec_from_file_location(fullname, PATH)
        return None


if __name__ == "__main__":
    os.environ["SYMPY_GROUND_TYPES"] = "python"
    sys.meta_path.insert(0, Override)
    sys.path.insert(0, sys.argv[1])
    runpy.run_path(sys.argv[2], run_name="__main__")
    if Path(sys.modules[TARGET].__file__).resolve() != PATH:
        raise RuntimeError("wrong candidate module")
