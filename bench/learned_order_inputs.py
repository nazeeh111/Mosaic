"""Fresh repository split. Only load the pinned functions and bounded lexical variants."""

from __future__ import annotations

import ast
import json
import math
import random
import re
import textwrap
import unicodedata
import warnings
from collections.abc import Iterable
from itertools import product
from pathlib import Path
from typing import Optional

from .evidence import require
from .kernels import Kernel, evaluate, flip, function, sites
from .sources import DATA, source

PINS = json.loads(Path(__file__).with_name("learned_order_inputs.json").read_bytes())


def inputs(name, rng):
    if name == "jellyfish":

        def word():
            return "".join(rng.choices("abced", k=rng.randrange(8)))

        left = word()
        return left, rng.choice([left, word(), word(), "", word()])
    if name == "qrcode":
        size = rng.randint(3, 7)
        weight = rng.choice([0.3, 0.5, 0.75])
        matrix = tuple(tuple(rng.random() < weight for _ in range(size)) for _ in range(size))
        return matrix, size
    if name == "convertdate":
        return (rng.randint(1_850_000, 2_620_000) + rng.choice([0, 0.5]),)
    if name == "geographiclib":
        return rng.randint(-20, 20), rng.randint(-20, 20)
    if name == "rich":
        radix = rng.choice([1000, 1024])
        unit = rng.choice([0, 1, 2, 3, 4, 5])
        size = radix**unit + rng.choice([-1, 0, 1, 20, 432, 1248, 654321])
        return size, ("kB", "MB", "GB", "TB", "PB", "EB"), radix
    if name == "xlsxwriter":
        column = "".join(rng.choices("ABCDEFGHIJKL", k=rng.randint(1, 3)))
        absolute = ("", "$")
        return (f"{rng.choice(absolute)}{column}{rng.choice(absolute)}{rng.randint(1, 10000)}",)
    if name == "period":
        return rng.randint(1800, 2200), rng.randint(1, 12), rng.randint(1, 28)
    if name == "scale":
        color = ", ".join(str(rng.randint(0, 255)) for _ in range(3))
        return (f"rgb({color})",)
    if name == "python_bidi":
        value = "".join(rng.choices("Aabשלוםשלום١٢ 3,.?", k=rng.randint(1, 12)))
        return value, bool(rng.getrandbits(1))
    raise ValueError(name)


def examples(name, *, grade=False):
    """Generate the complete input split before invoking any target code."""
    limit = 112 if grade else 48
    rng = random.Random("ordered:" + name)
    cases = {}
    for _ in range(10000):
        cases[inputs(name, rng)] = None
        if len(cases) == limit:
            return list(cases)
    if name == "rich" and grade:
        # Keep every original example in order. The frozen sampler has only 84.
        for offset, unit, radix in product(range(2, 10), range(6), (1000, 1024)):
            args = radix**unit + offset, ("kB", "MB", "GB", "TB", "PB", "EB"), radix
            cases[args] = None
            if len(cases) == limit:
                return list(cases)
    raise ValueError(f"insufficient examples for {name}")


class Transfer(Kernel):
    def __init__(self, name, *, grade=False):
        item = PINS[name]
        blob = source(item["url"], item["sha256"], DATA / "learned_order" / f"{name}.txt")
        self.name = name
        self.fn = item["function"]
        text = blob.decode()
        module = ast.parse(text)

        def isolate(name):
            (fn,) = [
                n for n in ast.walk(module) if isinstance(n, ast.FunctionDef) and n.name == name
            ]
            body = "".join(text.splitlines(True)[fn.lineno - 1 : fn.end_lineno])
            return textwrap.dedent(body)

        self.text = isolate(self.fn)
        self.env = {
            "math": math,
            "floor": math.floor,
            "Iterable": Iterable,
            "Optional": Optional,
            "bidirectional": unicodedata.bidirectional,
            "_IS_UCS2": False,
            "_SURROGATE_MIN": 55296,
            "_SURROGATE_MAX": 56319,
        }
        if name == "jellyfish":
            self.env["_check_type"] = function(
                isolate("_check_type"), "_check_type", {"warnings": warnings}
            )
        if name == "xlsxwriter":
            (assignment,) = [
                node
                for node in module.body
                if isinstance(node, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id == "re_range_parts" for t in node.targets)
            ]
            self.env["re_range_parts"] = re.compile(ast.literal_eval(assignment.value.args[0]))
        self.reference = function(self.text, self.fn, self.env)
        cases = []
        for args in examples(name, grade=grade):
            result = evaluate(self.reference, args)
            require(result[0] == "value", "unexpected input failure")
            cases.append((args, result))
        self.public = cases[:48]
        self.private = cases[48:]
        self.sites = []
        for site in sites(self.text):
            changed = flip(self.text, site)
            require(flip(changed, site) == self.text, "non-invertible token")
            try:
                verdict = self.measure(changed)
            except SyntaxError:
                continue
            if verdict.bit_count() < 48:
                self.sites.append(site)
        self.sites = self.sites[:10]
