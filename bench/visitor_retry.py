"""Look for a spacing and tag convention already in use by a structured renderer."""

from __future__ import annotations

import argparse
import ast
import textwrap
import time
from dataclasses import replace
from pathlib import Path

from mosaic.workspace import digest

from .evidence import read, require
from .sources import DATA
from .study import atomic, patch
from .visitor_study import CASE, grade, inputs
from .visitors import change, fragments, methods, render


def assignment(node):
    return (
        isinstance(node, ast.Assign)
        and len(node.targets) == 1
        and isinstance(node.targets[0], ast.Name)
    )


def styles(module, constructor):
    """Find a literal prefix passed to a concatenation and a tagged return."""
    for fn in ast.walk(module):
        if not isinstance(fn, ast.FunctionDef) or len(fn.body) < 2:
            continue
        join, last = fn.body[-2:]
        if not assignment(join) or not isinstance(last, ast.Return):
            continue
        value = last.value
        if not (
            isinstance(join.value, ast.Call)
            and isinstance(join.value.func, ast.Attribute)
            and len(join.value.args) == 2
            and isinstance(join.value.args[0], ast.Name)
            and isinstance(value, ast.Call)
            and ast.unparse(value.func) == constructor
            and len(value.args) == len(value.keywords) == 1
            and isinstance(value.args[0], ast.Starred)
            and ast.unparse(value.args[0].value) == join.targets[0].id
        ):
            continue
        tag = value.keywords[0]
        if not (
            tag.arg
            and isinstance(tag.value, ast.Attribute)
            and ast.unparse(tag.value.value) == constructor
            and any(isinstance(x, ast.Attribute) and x.attr == tag.arg for x in ast.walk(fn))
        ):
            continue
        tokens = {
            x.value.value
            for x in ast.walk(fn)
            if assignment(x)
            and x.targets[0].id == join.value.args[0].id
            and isinstance(x.value, ast.Constant)
            and isinstance(x.value.value, str)
        }
        for t in sorted(tokens):
            if t.strip() and t.strip() in tokens and t != t.lstrip():
                yield ast.unparse(join.value.func), tag.arg, ast.unparse(tag.value), t.strip()


def spaced(base, part, tokens):
    """Retain the donor reducer and adapt each noninitial tagged operand."""
    source = base[part.path]
    old = next(
        f
        for (_, name), f in methods(source).items()
        if name == part.function and f.body[0].lineno == part.start
    )
    op = ast.parse(textwrap.dedent(part.source)).body[0].value
    constructor = ast.unparse(op.func.value)
    sequence = ast.unparse(op.args[0].value)
    delimiter = old.body[-1].value.args[-1]
    if not isinstance(delimiter, ast.Constant) or not isinstance(delimiter.value, str):
        return None
    s = delimiter.value
    space = s[: len(s) - len(s.lstrip())]
    if not space or not s.strip() or "\n" in space:
        return None
    module = ast.parse(source)
    cls = next(
        c
        for c in module.body
        if isinstance(c, ast.ClassDef) and any(f.lineno == old.lineno for f in c.body)
    )
    options = {
        (join, attr, tag) for join, attr, tag, token in styles(cls, constructor) if token in tokens
    }
    if len(options) != 1:
        return None
    join, attr, tag = options.pop()
    if {a.arg for a in old.args.args} & {"values", "pos", "part"}:
        return None
    update = f"""values = {sequence}
for pos, part in enumerate(values):
    if pos and part.{attr} == {tag}:
        values[pos] = {constructor}(*{join}({space!r}, part), {attr}={tag})
return {ast.unparse(op.func)}(*values)"""
    return change(source, part.path, old, old.body[0], update, part.role, part.owner)


def revise(base, parts):
    tokens = set()
    for part in parts:
        if part.role == "child":
            branch = ast.parse(textwrap.dedent(part.source)).body[0]
            tokens.add(branch.body[0].value.left.value)
    return [spaced(base, p, tokens) or p if p.role == "structured" else p for p in parts]


def delegate(base, parts):
    """Control. Remove an interior CamelCase qualifier from the method name."""
    for p in parts:
        source = base[p.path]
        module = ast.parse(source)
        for c in module.body:
            if not isinstance(c, ast.ClassDef):
                continue
            functions = {n.name: n for n in c.body if isinstance(n, ast.FunctionDef)}
            fn = functions.get(p.function)
            if not fn or not fn.lineno < p.start <= fn.end_lineno:
                continue
            prefix, sep, tail = p.function.rpartition("_")
            for i, ch in enumerate(tail[1:], 1):
                sibling = prefix + sep + tail[i:]
                if ch.isupper() and sibling in functions:
                    a, b = [x.arg for x in fn.args.args]
                    replacement = f"return {a}.{sibling}({b})"
                    new = change(source, p.path, fn, fn.body[0], replacement, "delegate", p.owner)
                    yield replace(new, owner="base")
                    break


def prepare(folder):
    start = time.monotonic()
    _, base, trees = inputs(CASE)
    prepared = time.monotonic()
    parts = fragments(base, trees)
    old = read(folder / "plan.json")
    key = digest(render(base, parts))
    require(key == old["proposals"]["joint"]["tree"], "earlier choice changed")
    selection = read(folder / "selection.json")
    require(
        selection["answer"] == key and read(folder / f"gate-{key}.json")["passed"] is False,
        "missing initial rejection",
    )
    updated = revise(base, parts)
    require(sum(a != b for a, b in zip(parts, updated, strict=True)) == 1, "ambiguous revision")
    plans = {"revised": updated, "delegate": list(delegate(base, parts))}
    require(len(plans["delegate"]) == len(parts), "missing delegation")
    for i in range(len(updated)):
        plans[f"drop-{i}"] = updated[:i] + updated[i + 1 :]
    for owner in {v.owner for v in parts}:
        reduced = fragments(base, {k: v for k, v in trees.items() if k != owner})
        require(not reduced, "unexpected withdrawal")
        plans["withdraw-" + owner[:8]] = reduced
    manifest = {}
    for name, proposal in plans.items():
        tree = render(base, proposal)
        delta = patch(base, tree)
        dest = folder / (digest(tree) + ".patch")
        if not dest.exists():
            dest.write_bytes(delta)
        require(dest.read_bytes() == delta, "patch mismatch")
        manifest[name] = {"tree": digest(tree), "patch": digest(delta)}
        print(name, digest(tree)[:10], len(delta), flush=True)
    result = {
        "initial": digest(old),
        "rejection": digest(read(folder / f"gate-{key}.json")),
        "proposals": manifest,
        "setup": prepared - start,
        "generation": time.monotonic() - prepared,
        "version": digest(Path(__file__).read_bytes()),
    }
    file = folder / "retry.json"
    if file.exists():
        prior = read(file)
        require(
            {**result, "setup": prior["setup"], "generation": prior["generation"]} == prior,
            "changed retry",
        )
    else:
        atomic(file, result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["prepare", "run"])
    parser.add_argument("--out", type=Path, default=DATA / "visitor" / "trial")
    args = parser.parse_args()
    folder = args.out
    if args.stage == "prepare":
        prepare(folder)
        return
    plan = read(folder / "retry.json")
    require(digest(Path(__file__).read_bytes()) == plan["version"], "changed experiment")
    candidates = plan["proposals"]
    for name in ("revised", *[k for k in candidates if k != "revised"]):
        item = candidates[name]
        result = grade(CASE, folder, name, item, "probe", "probe")
        if name == "revised":
            seal = folder / "retry-selection.json"
            chosen = {
                "answer": item["tree"] if result.get("bits") == 127 else None,
                "plan": digest(plan),
                "first": digest(result),
            }
            if not seal.exists():
                atomic(seal, chosen)
            require(read(seal) == chosen, "selection drift")
        gate = grade(CASE, folder, name, item, "oracle", "gate")
        if gate.get("passed"):
            grade(CASE, folder, name, item, "oracle", "repeat")


if __name__ == "__main__":
    main()
