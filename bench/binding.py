"""Recognize an observed keyword mismatch and try the donor's switch both ways."""

from __future__ import annotations

import ast
import keyword
from collections import Counter
from dataclasses import dataclass

from mosaic.propagation import _parse, _span

from .evidence import sha


def functions(module):
    items = [n for n in module.body if isinstance(n, ast.FunctionDef)]
    counts = Counter(n.name for n in items)
    return {n.name: n for n in items if counts[n.name] == 1}


def parameters(fn):
    return [x.arg for x in (*fn.args.posonlyargs, *fn.args.args, *fn.args.kwonlyargs)]


def simple(fn):
    return not (fn.args.kwarg or fn.args.vararg or fn.args.posonlyargs or fn.args.kwonlyargs)


def binds(fn, previous, wanted):
    """Only one new Boolean input, used to set one field on a returned object."""
    if not (simple(fn) and simple(previous)) or wanted in parameters(fn):
        return
    present = parameters(fn)
    older = parameters(previous)
    extra = set(present) - set(older)
    if len(extra) != 1:
        return
    name = extra.pop()
    if [n for n in present if n != name] != older:
        return
    pos = present.index(name)
    if pos < len(older) - len(previous.args.defaults):
        return
    arg = fn.args.args[pos]
    if arg.annotation or pos < len(present) - len(fn.args.defaults):
        return
    default = fn.args.defaults[pos - len(present)]
    if not isinstance(default, ast.Constant) or type(default.value) is not bool:
        return
    readers = [n for n in ast.walk(fn) if isinstance(n, ast.Name) and n.id == name]
    if len(readers) != 1 or any(isinstance(n, ast.Name) and n.id == wanted for n in ast.walk(fn)):
        return
    reader = readers[0]
    end = fn.body[-1]
    if not (isinstance(end, ast.Return) and isinstance(end.value, ast.Name)):
        return
    for stmt in fn.body:
        if not (isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and stmt.value is reader):
            continue
        target = stmt.targets[0]
        if (
            isinstance(target, ast.Attribute)
            and isinstance(target.value, ast.Name)
            and target.value.id == end.value.id
            and target.attr == name
        ):
            yield arg, default, reader


def forwarding(text, wrapper, callee, wanted, default):
    """Forward along a direct call with a last positional or keyword argument."""
    if not simple(wrapper) or not wrapper.args.defaults or wanted in parameters(wrapper):
        return []
    uses = [
        n
        for n in ast.walk(wrapper)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == callee
    ]
    if len(uses) != 1 or any(isinstance(n, ast.Name) and n.id == wanted for n in ast.walk(wrapper)):
        return []
    call = uses[0]
    if not call.args and not call.keywords or any(k.arg == wanted for k in call.keywords):
        return []
    end = _span(text, wrapper.args.defaults[-1])[1]
    last = _span(text, (call.keywords or call.args)[-1])[1]
    return [(end, end, f", {wanted}={default}"), (last, last, f", {wanted}={wanted}")]


def edit(text, changes):
    for a, b, value in sorted(changes, reverse=True):
        text = text[:a] + value + text[b:]
    compile(text, "binding.py", "exec", dont_inherit=True)
    return text


@dataclass
class Binding:
    origin: str
    provider: str
    caller: str
    option: str
    requested: str
    rank: tuple
    variants: dict


def shape(module, name, default):
    """Favor switches with both a class default and a consumer, without a second writer."""
    declared = read = shadow = False
    for cls in module.body:
        if not isinstance(cls, ast.ClassDef):
            continue
        for stmt in cls.body:
            if (
                isinstance(stmt, ast.Assign)
                and len(stmt.targets) == 1
                and isinstance(stmt.targets[0], ast.Name)
                and stmt.targets[0].id == name
                and isinstance(stmt.value, ast.Constant)
                and stmt.value.value is default
            ):
                declared = True
        for n in ast.walk(cls):
            if (
                isinstance(n, ast.Attribute)
                and n.attr == name
                and isinstance(n.value, ast.Name)
                and n.value.id == "self"
            ):
                read |= isinstance(n.ctx, ast.Load)
                shadow |= isinstance(n.ctx, ast.Store)
    return not read, not declared, shadow


def candidates(base, inputs, events):
    """Take source and structured diagnostics only. No test verdicts or reference."""
    problems = {
        tuple(pair)
        for pair in events
        if len(pair) == 2
        and all(
            type(s) is str and s.isascii() and s.isidentifier() and not keyword.iskeyword(s)
            for s in pair
        )
    }
    alternatives = []
    for path, original in sorted(base.items()):
        if not path.endswith(".py") or not original or not (source := _parse(original)):
            continue
        before = functions(source)
        for key, tree in sorted(inputs.items()):
            text = tree[path]
            if text == original or not text or not (module := _parse(text)):
                continue
            after = functions(module)
            for name, wanted in sorted(problems):
                if name not in before or name not in after:
                    continue
                for arg, default, reader in binds(after[name], before[name], wanted):
                    rank = shape(module, arg.arg, default.value)
                    for caller, requested in sorted(problems):
                        if (
                            caller == name
                            or requested != wanted
                            or caller not in before
                            or caller not in after
                        ):
                            continue
                        variants = {}
                        for reverse in (False, True):
                            fallback = (not default.value) if reverse else default.value
                            forward = forwarding(text, after[caller], name, wanted, fallback)
                            if not forward:
                                continue
                            changes = [
                                (*_span(text, arg), wanted),
                                (*_span(text, default), repr(fallback)),
                                (*_span(text, reader), ("not " if reverse else "") + wanted),
                            ]
                            for mode, extra in (("direct", []), ("forward", forward)):
                                variant = mode + ("-reverse" if reverse else "")
                                variants[variant] = {**tree, path: edit(text, changes + extra)}
                        if variants:
                            alternatives.append(
                                Binding(key, name, caller, arg.arg, wanted, rank, variants)
                            )
    return sorted(alternatives, key=lambda x: (x.rank, x.origin, x.provider, x.caller))


def receipt(choice):
    return {
        "origin": choice.origin,
        "provider": choice.provider,
        "caller": choice.caller,
        "option": choice.option,
        "requested": choice.requested,
        "rank": list(choice.rank),
        "variants": {k: sha(v) for k, v in choice.variants.items()},
    }
