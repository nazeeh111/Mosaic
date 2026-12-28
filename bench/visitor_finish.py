"""Extend a learned prefix operation with other cases present in the same donors."""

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
from .visitor_retry import assignment, revise
from .visitor_study import CASE, grade, inputs
from .visitors import call, extraction, fragments, key, loops, methods, render, single_append


def updated(part, statements):
    raw = textwrap.dedent(part.source)
    indent = part.source[: len(part.source) - len(part.source.lstrip())]
    result = ast.unparse(statements) + "\n"
    if "\r\n" in raw:
        result = result.replace("\n", "\r\n")
    return replace(part, source=textwrap.indent(result, indent))


def second_branch(fn, part):
    """Factor a second, typed case only when the donor emits the same separator."""
    original = ast.parse(textwrap.dedent(part.source)).body
    first, fallback = original
    separator = fallback.value.func.value
    if not isinstance(separator, ast.Constant) or not isinstance(separator.value, str):
        return None
    for kind, attr, _, _ in extraction(fn):
        if not part.function.endswith(kind):
            continue
        for loop in loops(fn):
            variable = loop.target.id
            head = f"{variable}.{attr}[0]"
            for branch in loop.body:
                if not (
                    isinstance(branch, ast.If)
                    and len(branch.orelse) == 1
                    and isinstance(branch.orelse[0], ast.If)
                ):
                    continue
                later = branch.orelse[0]
                if not (
                    isinstance(later.test, ast.BoolOp)
                    and isinstance(later.test.op, ast.And)
                    and len(later.test.values) == 3
                    and len(later.body) == 2
                ):
                    continue
                typed, guard, sign = later.test.values
                capture, conditional = later.body
                if not (
                    ast.unparse(typed) == f"isinstance({variable}, {kind})"
                    and isinstance(guard, ast.Call)
                    and len(guard.args) == 2
                    and ast.unparse(guard.func) == "isinstance"
                    and ast.unparse(guard.args[0]) == head
                    and isinstance(guard.args[1], ast.Name)
                    and isinstance(sign, ast.Attribute)
                    and ast.unparse(sign.value) == head
                    and assignment(capture)
                    and ast.unparse(capture.value) == head
                    and isinstance(conditional, ast.If)
                ):
                    continue
                append = single_append(conditional.orelse)
                if not (
                    isinstance(append, ast.BinOp)
                    and isinstance(append.op, ast.Add)
                    and isinstance(append.left, ast.BinOp)
                    and isinstance(append.left.op, ast.Add)
                    and key(append.left.right) == key(separator)
                    and ast.unparse(append.left.left) == f"str({capture.targets[0].id})"
                ):
                    continue
                cls = guard.args[1].id
                providers = {
                    node.module
                    for node in loop.body
                    if isinstance(node, ast.ImportFrom)
                    and node.module
                    and not node.level
                    and any(a.name == cls and not a.asname for a in node.names)
                }
                if len(providers) != 1:
                    continue
                size, test = first.test.values
                element = ast.unparse(test.left)
                tail = ast.unparse(first.body[0].value.right)
                code = f"""from {providers.pop()} import {cls}
if {ast.unparse(size)} and isinstance({element}, {cls}) and {element}.{sign.attr}:
    return str({element}) + {separator.value!r} + {tail}"""
                include, extra = ast.parse(code).body
                return updated(part, [include, first, extra, fallback])
    return None


def alternative(base, pool):
    parts = revise(base, fragments(base, pool))
    tokens = {
        c.args[0].value
        for p in parts
        if p.role == "text"
        for c in ast.walk(ast.parse(textwrap.dedent(p.source)))
        if call(c, "startswith") and len(c.args) == 1 and isinstance(c.args[0], ast.Constant)
    }
    require(len(tokens) == 1, "ambiguous textual sign")
    token = tokens.pop()
    revised = []
    for p in parts:
        new = p
        if p.role == "structured":
            code = ast.parse(textwrap.dedent(p.source)).body
            branch = code[1].body[0]
            require(
                isinstance(branch, ast.If)
                and isinstance(branch.test, ast.BoolOp)
                and len(branch.test.values) == 2,
                "no position test",
            )
            name = code[1].target.elts[1].id
            observed = ast.parse(f"str({name}).startswith({token!r})", mode="eval").body
            branch.test.values[1] = ast.BoolOp(ast.Or(), [branch.test.values[1], observed])
            new = updated(p, code)
        elif p.role == "child":
            parent = next(x for x in parts if x.role == "text" and x.path == p.path)
            owner = methods(pool[p.owner][p.path])
            handler = next(
                fn
                for (c, k), fn in owner.items()
                if k == parent.function and (c, p.function) in owner
            )
            new = second_branch(handler, p) or p
        revised.append(new)
    return parts, revised


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["prepare", "run"])
    parser.add_argument("--out", type=Path, default=DATA / "visitor" / "trial")
    args = parser.parse_args()
    folder = args.out
    file = folder / "final-plan.json"
    version = digest(Path(__file__).read_bytes())
    if args.stage == "prepare":
        t = time.monotonic()
        _, base, pool = inputs(CASE)
        stamp = time.monotonic()
        parts, new = alternative(base, pool)
        prior = read(folder / "retry.json")
        require(
            digest(render(base, parts)) == prior["proposals"]["revised"]["tree"],
            "different precursor",
        )
        changes = [i for i in range(len(parts)) if parts[i] != new[i]]
        require(len(changes) == 2, "unexpected adaptation")
        proposals = {}
        for label, selection in [("combined", changes), *((f"only-{i}", [i]) for i in changes)]:
            tree = render(base, [new[i] if i in selection else p for i, p in enumerate(parts)])
            key = digest(tree)
            data = patch(base, tree)
            dest = folder / (key + ".patch")
            if not dest.exists():
                dest.write_bytes(data)
            require(dest.read_bytes() == data, "changed file")
            proposals[label] = {"tree": key, "patch": digest(data), "change": selection}
            print(label, key, flush=True)
        trial = {
            "prior": digest(prior),
            "version": version,
            "proposals": proposals,
            "setup": stamp - t,
            "generation": time.monotonic() - stamp,
        }
        if not file.exists():
            atomic(file, trial)
        existing = read(file)
        require(
            {**trial, "setup": existing["setup"], "generation": existing["generation"]} == existing,
            "different plan",
        )
        return
    plan = read(file)
    require(
        plan["version"] == version and plan["prior"] == digest(read(folder / "retry.json")),
        "plan changed",
    )
    for name, item in plan["proposals"].items():
        public = grade(CASE, folder, name, item, "probe", "probe")
        if name == "combined":
            choice = {
                "plan": digest(plan),
                "first": digest(public),
                "answer": item["tree"] if public.get("bits") == 127 else None,
            }
            seal = folder / "final-selection.json"
            if not seal.exists():
                atomic(seal, choice)
            require(read(seal) == choice, "changed selection")
        result = grade(CASE, folder, name, item, "oracle", "gate")
        if result.get("passed"):
            grade(CASE, folder, name, item, "oracle", "repeat")


if __name__ == "__main__":
    main()
