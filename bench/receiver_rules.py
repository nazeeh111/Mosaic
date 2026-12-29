"""Two small, explicit grammars for moving existing Python behavior to its receiver."""

from __future__ import annotations

import ast
from collections import defaultdict

from mosaic.propagation import _span


def functions(cls):
    return {m.name: m for m in cls.body if isinstance(m, ast.FunctionDef)}


def rewrite(text, changes):
    # AST columns are UTF-8 bytes. Only replace the selected spans, including
    # neither comments nor docstrings that happen to use the same spellings.
    edits = sorted((*_span(text, node), value) for node, value in changes)
    last = len(text)
    for a, b, value in reversed(edits):
        if not (0 <= a < b <= last):
            raise ValueError("overlapping edits")
        text = text[:a] + value + text[b:]
        last = a
    ast.parse(text)
    return text


def spelling(node):
    return node.id if isinstance(node, ast.Name) else None


def bindings(module):
    return {
        spelling(s.targets[0]): s.value
        for s in module.body
        if isinstance(s, ast.Assign) and len(s.targets) == 1 and spelling(s.targets[0])
    }


def redirects(text, *, copy=True, instance="type", constructors=True):
    """Find an alias to a static factory that allocates its enclosing class."""
    module = ast.parse(text)
    aliases = bindings(module)
    for cls in module.body:
        if not isinstance(cls, ast.ClassDef):
            continue
        owners = {cls.name, *(k for k, v in aliases.items() if spelling(v) == cls.name)}
        for alias, ref in aliases.items():
            if not isinstance(ref, ast.Attribute) or spelling(ref.value) not in owners:
                continue
            members = functions(cls)
            factory = members.get(ref.attr)
            if not factory or [spelling(n) for n in factory.decorator_list] != ["staticmethod"]:
                continue
            calls = [
                c
                for c in ast.walk(factory)
                if isinstance(c, ast.Call)
                and isinstance(c.func, ast.Attribute)
                and c.func.attr == "__new__"
                and c.args
                and spelling(c.args[0]) in owners
            ]
            if len(calls) != 1:
                continue
            changes = [(calls[0].args[0], "cls")]
            roles = defaultdict(list)
            for name, method in members.items():
                decorators = [spelling(n) for n in method.decorator_list]
                if decorators not in ([], ["classmethod"], ["staticmethod"]):
                    continue
                # Abstain on nested scopes that can shadow the receiver.
                if any(
                    any(
                        isinstance(q, ast.Call) and spelling(q.func) in owners | {alias}
                        for q in ast.walk(n)
                    )
                    for n in ast.walk(method)
                    if n is not method and isinstance(n, (ast.FunctionDef, ast.Lambda))
                ):
                    continue
                static = decorators == ["staticmethod"]
                first = method.args.args[0].arg if method.args.args else None
                if static:
                    mode, receiver = "static", "cls"
                elif first and (name == "__new__" or decorators):
                    mode, receiver = "class", first
                elif first:
                    mode, receiver = (
                        "instance",
                        f"type({first})" if instance == "type" else f"{first}.__class__",
                    )
                else:
                    continue
                if (
                    receiver == "cls"
                    and static
                    and any(isinstance(n, ast.Name) and n.id == "cls" for n in ast.walk(method))
                ):
                    continue
                edits = []
                for c in ast.walk(method):
                    if not isinstance(c, ast.Call):
                        continue
                    if spelling(c.func) == alias:
                        edits.append((c.func, receiver + "." + ref.attr))
                    elif constructors and spelling(c.func) in owners:
                        edits.append((c.func, receiver))
                    elif (
                        constructors
                        and isinstance(c.func, ast.Attribute)
                        and spelling(c.func.value) in owners
                        and c.func.attr in members
                        and any(
                            spelling(n) == "classmethod"
                            for n in members[c.func.attr].decorator_list
                        )
                    ):
                        edits.append((c.func.value, receiver))
                if not edits and method is not factory:
                    continue
                if static:
                    if method.args.posonlyargs or not (method.args.args or method.args.vararg):
                        continue
                    changes.append((method.decorator_list[0], "classmethod"))
                    if method.args.args:
                        arg = method.args.args[0]
                    else:
                        arg = method.args.vararg
                        # The star belongs to the signature, outside the arg node.
                        original = ast.get_source_segment(text, arg)
                        if original != arg.arg:
                            continue
                        arg = ast.copy_location(ast.Name(), arg)
                        arg.col_offset -= 1
                    changes.append((arg, "cls, " + ast.get_source_segment(text, arg)))
                if copy and name == "__new__":
                    # A shortcut returning the input must only do so if it
                    # already belongs to the requested class. Keep the fallthrough.
                    for branch in (q for q in ast.walk(method) if isinstance(q, ast.If)):
                        test = branch.test
                        if not (
                            isinstance(test, ast.Call)
                            and spelling(test.func) == "isinstance"
                            and len(test.args) == 2
                            and spelling(test.args[1]) in owners
                            and spelling(test.args[0])
                            and len(branch.body) == 2
                            and isinstance(branch.body[0], ast.If)
                            and isinstance(branch.body[1], ast.Return)
                        ):
                            continue
                        guard = branch.body[0]
                        param = spelling(test.args[0])
                        if (
                            len(guard.body) == 1
                            and isinstance(guard.body[0], ast.Return)
                            and spelling(guard.body[0].value) == param
                        ):
                            edits.append(
                                (
                                    guard.test,
                                    f"({ast.unparse(guard.test)}) and isinstance({param}, {first})",
                                )
                            )
                changes.extend(edits)
                roles[mode].append(name)
            yield (
                rewrite(text, changes),
                {
                    "owner": cls.name,
                    "factory": ref.attr,
                    "sites": dict(roles),
                    "edits": len(changes),
                },
            )


def child_rules(text):
    """Extract a parent switch followed by a child flag in a collection traversal."""
    for loop in ast.walk(ast.parse(text)):
        if not isinstance(loop, ast.For):
            continue
        collection = loop.iter
        if (
            isinstance(collection, ast.Call)
            and spelling(collection.func) == "enumerate"
            and collection.args
        ):
            collection = collection.args[0]
        if not isinstance(collection, ast.Attribute) or not spelling(collection.value):
            continue
        names = {n.id for n in ast.walk(loop.target) if isinstance(n, ast.Name)}
        for branch in ast.walk(loop):
            if (
                not isinstance(branch, ast.If)
                or not branch.orelse
                or not isinstance(branch.orelse[0], ast.If)
            ):
                continue
            switch, flag = branch.test, branch.orelse[0].test
            if (
                isinstance(switch, ast.Attribute)
                and spelling(switch.value) == spelling(collection.value)
                and isinstance(flag, ast.Attribute)
                and spelling(flag.value) in names
            ):
                yield switch.attr, collection.attr, flag.attr


def distribute(text, rule, attributes, *, eligible=True):
    """Lift one group-level flag write over a parallel collection of output objects."""
    switch, children, flag = rule
    for branch in ast.walk(ast.parse(text)):
        if not (
            isinstance(branch, ast.If)
            and not branch.orelse
            and len(branch.body) == 1
            and isinstance(branch.body[0], ast.Assign)
            and len(branch.body[0].targets) == 1
        ):
            continue
        store = branch.body[0]
        target = store.targets[0]
        if not (
            isinstance(target, ast.Subscript)
            and isinstance(target.slice, ast.Constant)
            and target.slice.value == flag
            and spelling(target.value)
            and isinstance(store.value, ast.Constant)
            and store.value.value is True
        ):
            continue
        tests = list(ast.walk(branch.test))
        parents = [
            n.value
            for n in tests
            if isinstance(n, ast.Attribute)
            and n.attr == flag
            and isinstance(n.value, ast.Attribute)
        ]
        calls = [
            n
            for n in tests
            if isinstance(n, ast.Call)
            and isinstance(n.func, ast.Attribute)
            and spelling(n.func.value)
        ]
        if len(parents) != 1 or len(calls) != 1:
            continue
        parent = ast.unparse(parents[0])
        output = spelling(calls[0].func.value)
        parts = output + "s"
        if parts not in attributes or target.value.id not in attributes:
            continue
        expr = "child." + flag
        if eligible:
            check = ast.unparse(calls[0])
            expr += " and part." + check[len(output) + 1 :]
        lines = [
            f"if not getattr({parent}, {switch!r}, True) and hasattr({output}, {parts!r}):",
            f"    for child, part in zip({parent}.{children}, {output}.{parts}):",
            f"        part.{target.value.id}[{flag!r}] = {expr}",
            "else:",
            "    " + ast.unparse(store),
        ]
        yield (
            rewrite(text, [(store, ("\n" + " " * store.col_offset).join(lines))]),
            {"rule": list(rule), "line": branch.lineno, "eligible": eligible},
        )
