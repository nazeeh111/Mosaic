"""Read pinned EvalPlus archives as data. No submissions run in this module."""

from __future__ import annotations

import argparse
import ast
import gzip
import io
import json
import warnings
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

from .evidence import read, require, sha
from .sources import DATA, source

LOCK = read(Path(__file__).with_name("collective.json"))
ROOT = DATA / "collective"
SAMPLES = "https://github.com/evalplus/evalplus/releases/download/v0.1.0"
BUILTINS = LOCK["builtins"]
METHODS = set(LOCK["methods"])
UNSUPPORTED = (
    ast.While,
    ast.With,
    ast.AsyncFunctionDef,
    ast.Lambda,
    ast.Global,
    ast.Nonlocal,
    ast.Import,
    ast.ImportFrom,
    ast.Yield,
    ast.YieldFrom,
    ast.ClassDef,
    ast.Delete,
    ast.Pow,
    ast.LShift,
    ast.RShift,
    ast.MatMult,
    ast.Raise,
    ast.Try,
    ast.Assert,
    ast.NamedExpr,
    ast.Await,
    ast.AsyncFor,
)


def assets():
    for model, checksum in LOCK["samples"].items():
        yield ROOT / "raw" / f"human-{model}.zip", f"{SAMPLES}/{model}_temp_0.0.zip", checksum
    for name, path in (
        ("inputs", "raw/human-data.gz"),
        ("guest", "runtime/python-3.14.7-wasi_sdk-24.zip"),
    ):
        entry = LOCK[name]
        yield ROOT / path, entry["url"], entry["sha256"]


def blobs(fetch=False):
    for path, url, checksum in assets():
        if not fetch and not path.exists():
            raise ValueError("fetch the pinned inputs with python -m bench.collective_data --fetch")
        yield source(url, checksum, path)


def normalized(text, name):
    """Define a small study population. This filter is not a sandbox."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            nodes = ast.parse(text).body
            if any(not isinstance(n, (ast.FunctionDef, ast.Import, ast.ImportFrom)) for n in nodes):
                return
            (fn,) = [n for n in nodes if isinstance(n, ast.FunctionDef)]
            a = fn.args
            if (
                fn.name != name
                or fn.decorator_list
                or a.kwonlyargs
                or a.kwarg
                or a.defaults
                or a.vararg
                or a.posonlyargs
                or not 1 <= len(a.args) <= 3
            ):
                return
            args = [arg.arg for arg in a.args]
            fn.returns = None
            for arg in a.args:
                arg.annotation = None
            if ast.get_docstring(fn) is not None:
                fn.body = fn.body[1:]
            body = list(ast.walk(fn))
            if not fn.body or len(body) > 180:
                return
            local = {n.id for n in body if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
            names = set(BUILTINS) | local | set(args)
            for n in body:
                if isinstance(n, UNSUPPORTED) or (isinstance(n, ast.FunctionDef) and n is not fn):
                    return
                if isinstance(n, ast.comprehension) and n.is_async:
                    return
                if isinstance(n, ast.Name) and (n.id.startswith("__") or n.id not in names):
                    return
                if isinstance(n, ast.Attribute) and n.attr not in METHODS:
                    return
                if isinstance(n, ast.Call) and not (
                    isinstance(n.func, ast.Attribute)
                    or isinstance(n.func, ast.Name)
                    and n.func.id in BUILTINS
                ):
                    return
                if isinstance(n, ast.Constant):
                    v = n.value
                    if (
                        type(v) is int
                        and abs(v) > 100000
                        or isinstance(v, (str, bytes))
                        and len(v) > 128
                    ):
                        return
            result = ast.unparse(fn) + "\n"
            compile(result, "function.py", "exec")
            return args, result
    except (SyntaxError, ValueError, RecursionError, OverflowError):
        return


def bounded(value):
    if isinstance(value, int):
        return abs(value) <= 512
    if isinstance(value, str):
        return len(value) <= 128 and value.isascii()
    return (
        isinstance(value, list)
        and len(value) <= 40
        and all(isinstance(n, int) and abs(n) <= 512 for n in value)
    )


def examples(item, arity):
    def unique(cases):
        return {sha(c): c for c in cases if len(c) == arity and all(map(bounded, c))}

    base = unique(item["base_input"])
    rest = unique(item["plus_input"])
    if len(base) != len({sha(c) for c in item["base_input"]}) or len(base) < 3:
        return
    extra = [rest[k] for k in sorted(rest.keys() - base.keys())]
    if len(extra) >= 36:
        return list(base.values()) + extra[:12], extra[12:140]


def inventory(fetch=False):
    # All archives contain the same 164 task numbers. Never unpack a model path.
    raw = defaultdict(dict)
    files = iter(blobs(fetch))
    for model in LOCK["samples"]:
        with zipfile.ZipFile(io.BytesIO(next(files))) as archive:
            for entry in archive.infolist():
                if entry.filename.endswith("/0.py"):
                    number = int(entry.filename.split("/")[-2].removeprefix("HumanEval_"))
                    require(
                        0 <= number < 164 and model not in raw[number] and entry.file_size <= 65000,
                        "bad submission",
                    )
                    raw[number][model] = archive.read(entry).decode()
    rows = [json.loads(line) for line in gzip.decompress(next(files)).splitlines()]
    runtime = next(files)
    require(
        len(rows) == 164 and len(raw) == 164 and all(len(v) == 31 for v in raw.values()),
        "archive grid",
    )
    counts, cases = Counter(), []
    for i, item in enumerate(rows):
        require(item["task_id"] == f"HumanEval/{i}", "task order")
        name = item["entry_point"]
        ref = normalized(item["prompt"] + item["canonical_solution"], name)
        if not ref or item["atol"] != 0:
            counts["reference"] += 1
            continue
        args, answer = ref
        inputs = examples(item, len(args))
        if not inputs:
            counts["inputs"] += 1
            continue
        programs = defaultdict(list)
        for model, text in raw[i].items():
            candidate = normalized(text, name)
            if candidate and candidate[0] == args:
                programs[candidate[1]].append(model)
        if len(programs) < 2:
            counts["donors"] += 1
            continue
        counts["development" if i % 4 == 0 else "transfer"] += 1
        cases.append(
            {
                "n": i,
                "fn": name,
                "args": args,
                "public": inputs[0],
                "gate": inputs[1],
                "reference": answer,
                "variants": dict(programs),
            }
        )
    return cases, counts, runtime


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="download missing public assets")
    cases, counts, _ = inventory(parser.parse_args().fetch)
    print(dict(counts))
    print("Screen digest", sha(cases))
