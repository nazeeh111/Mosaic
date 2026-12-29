"""Enumerate the current edit space and test one uninstrumented program per syntax pair."""

from __future__ import annotations

import argparse
import ast
import json
import warnings
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace

from mosaic.edits import Space

from .evidence import require, sha
from .fallback_pool import CASE, load
from .fallback_trial import CHECK, NAMES, elapsed, fixture, probe, store, tick
from .native import checkout, read

CLASSES = {"django/forms/boundfield.py": "BoundWidget", "django/forms/widgets.py": "Widget"}


def method(text, path):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        try:
            module = ast.parse(text)
            compile(module, path, "exec")
        except (SyntaxError, ValueError):
            return
    (owner,) = [n for n in module.body if isinstance(n, ast.ClassDef) and n.name == CLASSES[path]]
    (fn,) = [n for n in owner.body if isinstance(n, ast.FunctionDef) and n.name == "id_for_label"]
    signature = sha(ast.dump(fn))
    body, fn.body = fn.body, []
    remaining = sha(ast.dump(module))
    fn.body = body
    return [signature, remaining, fn]


def direct(fn, choices):
    """Independently check the captured arguments, narrowly restricted to reviewed accessors."""
    for n in ast.walk(fn):
        if isinstance(n, ast.Name):
            require(n.id in {"self", "property", "widget_id"}, "unexpected name")
        elif isinstance(n, ast.Attribute):
            require(n.attr in {"get", "data"}, "unexpected attribute")
        elif isinstance(n, ast.Call):
            require(ast.unparse(n.func) == "self.data['attrs'].get", "unexpected call")
        else:
            require(
                isinstance(
                    n,
                    (
                        ast.FunctionDef,
                        ast.arguments,
                        ast.arg,
                        ast.Constant,
                        ast.Load,
                        ast.Store,
                        ast.Subscript,
                        ast.Return,
                        ast.Compare,
                        ast.In,
                        ast.If,
                        ast.BoolOp,
                        ast.And,
                        ast.Or,
                        ast.BinOp,
                        ast.Mod,
                        ast.Tuple,
                        ast.Expr,
                        ast.Assign,
                    ),
                ),
                "unexpected accessor",
            )
    env = {"__builtins__": {"property": property}}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        exec(compile(ast.Module(body=[fn], type_ignores=[]), "accessor.py", "exec"), env)  # noqa: S102
    try:
        values = [env["id_for_label"].fget(SimpleNamespace(data=choice)) for choice in choices]
    except (KeyError, TypeError, AttributeError, IndexError, ValueError) as exc:
        return type(exc).__name__
    return "absent" if values == [None, None] else "fabricated"


def classify(base, inputs, choices):
    space = Space(base, list(inputs.values()))
    universe, done = space.universe(65536)
    require(done and len(universe) == 3072 and not space.required, "different edit space")
    cache = defaultdict(dict)
    groups = defaultdict(list)
    invalid = []
    hashes = {}
    direct_results = {}
    for mask in universe:
        tree = space.render(mask)
        hashes[mask] = sha(tree)
        signatures = {}
        for path, text in tree.items():
            versions = cache[path]
            if text not in versions:
                versions[text] = method(text, path)
            result = versions[text]
            if result is not None:
                signatures[path] = result[:2]
        if signatures.keys() != base.keys():
            invalid.append(mask)
            continue
        key = sha(signatures)
        groups[key].append(mask)
        name = "django/forms/boundfield.py"
        direct_results[mask] = direct(cache[name][tree[name]][2], choices)
    for group in cache.values():
        require(len({r[1] for r in group.values() if r}) == 1, "unrelated AST changes")
    require(len(set(hashes.values())) == len(universe), "duplicate bytes")
    require(
        len(groups) == 192 and {len(v) for v in groups.values()} == {8},
        "changed equivalence classes",
    )
    return (
        space,
        dict(groups),
        {
            "parent": sha(base),
            "inputs": list(inputs),
            "conflicts": {str(b): v for b, v in space.conflicts.items()},
            "needs": space.needs,
            "syntax": invalid,
            "trees": sha(sorted(hashes.items())),
            "direct": {str(m): r for m, r in direct_results.items()},
        },
    )


def sample(space, groups, root, log):
    """Check each saved observation before skipping a completed group."""
    records = {}
    fingerprint = sha(CHECK.read_bytes())
    if log.exists():
        for line in log.read_bytes().splitlines():
            row = json.loads(line)
            key, recorded = row["group"], row.pop("id")
            require(
                key not in records
                and recorded == sha(row)
                and row["check"] == fingerprint
                and row["class"] == groups[key]
                and row["tree"] == sha(space.render(row["mask"])),
                "invalid saved observation",
            )
            records[key] = row
    with log.open("a") as stream:
        for key, masks in sorted(groups.items()):
            if key in records:
                continue
            mask = min(masks, key=lambda m: (m.bit_count(), m))
            program = space.render(mask)
            bits, errors, seconds, cpu = probe(root, program)
            row = {
                "group": key,
                "class": masks,
                "mask": mask,
                "tree": sha(program),
                "check": fingerprint,
                "measurement": {
                    "checks": {k: bool(bits & 1 << i) for i, k in enumerate(NAMES)},
                    "errors": errors,
                    "seconds": seconds,
                    "cpu": cpu,
                },
            }
            print(json.dumps(row | {"id": sha(row)}), file=stream, flush=True)
            records[key] = row
    return list(records.values())


def pack(space, groups, data, rows):
    """Share the full check vector only across exact syntax matches, and test disabled directly."""
    require(len(rows) == len(groups), "missing observations")
    results = {}
    for row in rows:
        key, mask = row["group"], row["mask"]
        require(
            key not in results
            and row["class"] == groups[key]
            and mask == min(groups[key], key=lambda n: (n.bit_count(), n))
            and sha(space.render(mask)) == row["tree"],
            "different representative",
        )
        r = row["measurement"]
        names = r["checks"]
        require(
            list(names) == NAMES and all(type(v) is bool for v in names.values()), "public checks"
        )
        bits = sum(1 << i for i, k in enumerate(NAMES) if names[k])
        expected = dict(r["errors"]).get(
            "disabled", "absent" if names["disabled"] else "fabricated"
        )
        require(
            all(data["direct"][str(m)] == expected for m in groups[key]), "disabled behavior drift"
        )
        results[key] = [groups[key], mask, row["tree"], bits, r["errors"], r["seconds"], r["cpu"]]
    return data | {"groups": results}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("work", type=Path)
    dest = p.parse_args().work
    dest.mkdir(exist_ok=True, parents=True)
    base, inputs, _ = load()
    with checkout(CASE, tests=False) as root:
        require(read(root, CASE) == base, "wrong base")
        start = tick()
        choices = fixture(root, "disabled")
        space, groups, data = classify(base, inputs, choices)
        data["classify"] = elapsed(start)
        rows = sample(space, groups, root, dest / "grid.jsonl")
        store(dest / "grid.json.gz", pack(space, groups, data, rows))
