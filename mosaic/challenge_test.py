"""Export one deliberate choice as a standalone unittest, with opposing controls."""

from __future__ import annotations

from .execution import execute
from .workspace import digest, path_ok, read_tree


def native(value):
    if isinstance(value, list):
        return [native(x) for x in value]
    if isinstance(value, dict):
        if "tuple" in value:
            return tuple(native(x) for x in value["tuple"])
        if "record" in value:
            name, fields, parts = value["record"]
            return {name: dict(zip(fields, map(native, parts), strict=True))}
        return {k: native(v) for k, v in value["dict"].items()}
    return value


def render(call, args, expect, depth):
    path, name = call.rsplit(":", 1)
    # Interpolate only Python literals from the validated JSON protocol.
    return f'''"""Regression test for {name}, from a reviewed difference."""

import importlib
import json
import sys
import unittest
from pathlib import Path


def exact(value):
    kind = type(value)
    if kind is list:
        return [exact(v) for v in value]
    if kind is tuple:
        return {{"tuple": [exact(v) for v in value]}}
    if isinstance(value, tuple) and type(vars(kind).get("_fields")) is tuple:
        name = kind.__module__ + "." + kind.__qualname__
        return {{"record": [name, list(kind._fields), [exact(x) for x in tuple.__iter__(value)]]}}
    if kind is dict and all(type(k) is str for k in value):
        return {{"dict": {{k: exact(v) for k, v in value.items()}}}}
    if value is None or kind in (bool, int, float, str):
        return value
    raise TypeError("unsupported return type")


class TestReviewedBehavior(unittest.TestCase):
    def test_{name}(self):
        root = Path(__file__).resolve().parents[{depth}]
        path = root / {path!r}
        parent = path.parent
        while parent != root and (parent / "__init__.py").is_file():
            parent = parent.parent
        parts = list(path.relative_to(parent).with_suffix("").parts)
        if parts[-1] == "__init__":
            parts.pop()
        original = sys.path[:]
        self.addCleanup(setattr, sys, "path", original)
        sys.path = list(dict.fromkeys(map(str, (parent, root, path.parent)))) + original
        module = importlib.import_module(".".join(parts))
        self.assertEqual(Path(module.__file__).resolve(), path)
        function = getattr(module, {name!r})

        expected = {expect!r}
        try:
            result = function(*{args!r})
        except Exception as exc:
            cls = type(exc)
            actual = {{"raises": cls.__module__ + "." + cls.__qualname__}}
        else:
            actual = {{"returns": exact(result)}}
        self.assertEqual(json.dumps(actual, sort_keys=True, allow_nan=False),
                         json.dumps(expected, sort_keys=True, allow_nan=False),
                         "reviewed behavior changed")


if __name__ == "__main__":
    unittest.main()
'''


def export(versions, call, args, values, chosen, destination, cost, current):
    repo = versions[0].ws.repo
    target = destination.absolute()
    if not target.is_relative_to(repo) or target.resolve() != target:
        raise ValueError("choose a new test inside this repository")
    rel = target.relative_to(repo)
    if not path_ok(rel.as_posix()) or target.suffix != ".py" or not target.parent.is_dir():
        raise ValueError("use a new .py file under an existing project directory")
    depth = len(rel.parts) - 1
    text = render(call, args, chosen["result"], depth)
    for v, observed in zip(versions, values, strict=True):
        if str(rel) in v.ws.files or str(rel) in v.tree:
            raise ValueError("test path already used by a compared version")
        positive = v.identity in chosen["versions"]
        # A failed assertion is meaningful only if this same test can also
        # reproduce the rejected version's exact observation.
        controls = [(text, positive)]
        if not positive:
            controls.append((render(call, args, observed, depth), True))
        for source, expect_pass in controls:
            with v.ws.checkout(v.tree) as root:
                test = root / rel
                test.parent.mkdir(parents=True, exist_ok=True)
                with test.open("x", encoding="utf-8") as f:
                    f.write(source)
                v.ws.require_fingerprint(v.fingerprint)
                r = execute(root, ["{python}", "-I", "-B", str(test)], v.ws.spec.get("timeout", 30))
                cost["tests"] += 1
                v.ws.require_fingerprint(v.fingerprint)
                if (
                    r["status"] != "exit"
                    or r["exit"] != int(not expect_pass)
                    or "Ran 1 test" not in r["stderr"]
                    or (
                        not expect_pass
                        and "AssertionError: reviewed behavior changed" not in r["stderr"]
                        and " : reviewed behavior changed" not in r["stderr"]
                    )
                    or read_tree(root, v.ws.base) != v.tree
                    or test.read_text(encoding="utf-8") != source
                ):
                    raise ValueError("regression test failed to separate the reviewed versions")
    if current:
        current()
    with target.open("x", encoding="utf-8") as f:
        f.write(text)
    return {
        "path": str(target),
        "sha256": digest(target.read_bytes()),
        "versions_checked": len(versions),
    }
