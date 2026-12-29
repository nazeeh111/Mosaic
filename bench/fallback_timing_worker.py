"""Run only the two reviewed orders of the frozen Django public panel."""

import ast
import json
import sys
import warnings
from contextlib import contextmanager
from functools import cache
from pathlib import Path
from types import CodeType

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bench.evidence import require, sha

PANEL = "1380254dee68cbbd410ea49661256e1c2e39cac35af7983b847f5f000496de5d"
BASE = "bf92346eb069ede063db4e89518c73512373d965e543e4ae5c77452d90a1bd8d"
WINNER = "c1f7afffd95efe0a27d2617df7124e4fc202cc5ab7f6d889a2524de85fba50df"
EDITABLE = {"django/forms/boundfield.py": "BoundWidget", "django/forms/widgets.py": "Widget"}


def reviewed(trees):
    order = list(trees)
    require(PANEL in {sha(order), sha(order[::-1])}, "unreviewed panel")
    require(all(sha(tree) == key for key, tree in trees.items()), "unreviewed source")


@cache
def extract(path, text):
    """Check the rest of the module, including the target's complete header."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        syntax = ast.parse(text)
        module = compile(syntax, path, "exec", dont_inherit=True)
    target = EDITABLE[path]
    (cls,) = [x for x in syntax.body if isinstance(x, ast.ClassDef) and x.name == target]
    (fn,) = [x for x in cls.body if isinstance(x, ast.FunctionDef) and x.name == "id_for_label"]
    fn.body = []

    def nested(owner, name):
        (code,) = [c for c in owner.co_consts if isinstance(c, CodeType) and c.co_name == name]
        return code

    code = nested(nested(module, target), fn.name)
    return sha(ast.dump(syntax)), code


@contextmanager
def installed(changes):
    old = {fn: fn.__code__ for fn in changes}
    try:
        for fn, code in changes.items():
            fn.__code__ = code
        yield
    finally:
        for fn, code in old.items():
            fn.__code__ = code


def replay(trees, functions, observe):
    baseline = {p: extract(p, text)[0] for p, text in trees[BASE].items()}
    out = {}
    for key, tree in trees.items():
        try:
            edits = {p: extract(p, text) for p, text in tree.items()}
        except SyntaxError:
            out[key] = [0, ["syntax"]]
            continue
        if any(sig != baseline[p] or code.co_freevars for p, (sig, code) in edits.items()):
            continue  # A reviewed but unsupported edit needs a separate fresh process.
        with installed({functions[p]: part[1] for p, part in edits.items()}):
            out[key] = observe()
    return out


def prime(root):
    """Build the ordinary CPython cache for just the imported immutable Django files."""
    import py_compile

    support = {
        Path(m.__file__)
        for name, m in sys.modules.items()
        if name.startswith("django.") and getattr(m, "__file__", None)
    }
    paths = {p for p in support if p.suffix == ".py" and p.is_relative_to(root / "django")}
    for path in paths - {root / p for p in EDITABLE}:
        py_compile.compile(str(path), doraise=True)


def main():
    root = Path.cwd()
    trees = json.load(sys.stdin)
    initial = sha({p: (root / p).read_bytes().decode() for p in EDITABLE})
    if trees:
        reviewed(trees)
        require(initial == BASE, "expected a clean Django checkout")
    else:
        require(initial in {BASE, WINNER}, "unreviewed first tree")
    sys.path[:0] = [str(root), sys.argv[1]]
    from bench import expansion_checks, probes
    from bench.fixtures import fallback_labels

    probes.django_setup()
    from django import forms
    from django.forms import boundfield, widgets

    fallback_labels.forms = forms
    functions = {}
    for (p, owner), module in zip(EDITABLE.items(), (boundfield, widgets), strict=True):
        require(Path(module.__file__).samefile(root / p), "wrong Django module")
        descriptor = vars(getattr(module, owner))["id_for_label"]
        functions[p] = descriptor.fget if isinstance(descriptor, property) else descriptor

    def observe():
        answer = fallback_labels.public(expansion_checks.labels())
        bits = sum(1 << i for i, passed in enumerate(answer["checks"].values()) if passed)
        return [bits, answer["errors"]]

    if trees:
        results = replay(trees, functions, observe)
    else:
        results = {initial: observe()}
        prime(root)
    print(json.dumps(results))


if __name__ == "__main__":
    main()
