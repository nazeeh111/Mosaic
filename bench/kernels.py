"""Controlled fault injection and deterministic local repair agents."""

from __future__ import annotations

import ast
import collections
import datetime
import io
import itertools
import json
import random
import tokenize
from pathlib import Path

from .sources import DATA, source

MANIFEST = Path(__file__).with_name("kernels.json")
DEVELOPMENT = ("calendar", "help", "ranges")
TRANSFER = ("size", "windows", "batches")
FRESH = ("easter", "range_valid", "truncate", "rgb", "hsv", "yiq")
PAIRS = [
    ("<", ">="),
    (">", "<="),
    ("==", "!="),
    ("+", "-"),
    ("or", "and"),
    ("0", "1"),
    ("2", "3"),
    ("4", "5"),
    ("7", "6"),
    ("53", "52"),
    ("1000", "1024"),
]
TOGGLE = {a: b for pair in PAIRS for a, b in [pair, pair[::-1]]}


def samples(name, rng):
    if name == "easter":
        yield rng.randint(1700, 2300), rng.randint(1, 3)
    elif name == "range_valid":
        yield tuple(rng.choice([None, 0, -1, *range(12)]) for _ in range(3))
    elif name == "truncate":
        sep = rng.choice([" ", "-"])
        text = sep.join(
            rng.choice(["unit", "output", "ii", "µ", "task", "1234"])
            for _ in range(rng.randint(1, 9))
        )
        yield text, rng.randint(0, 30), bool(rng.getrandbits(1)), sep, bool(rng.getrandbits(1))
    elif name in {"rgb", "hsv", "yiq"}:
        yield tuple(rng.randint(0, 20) / 20 for _ in range(3))
    elif name == "calendar":
        yield (
            rng.randint(1950, 2090),
            rng.choice([0, 1, 2, 13, 52, 53, 54]),
            rng.choice([0, 1, 2, 5, 6, 7, 8]),
        )
    elif name == "help":
        words = [
            rng.choice(["bird", "red", "a", "special", "ok.", "run", "longer"])
            for _ in range(rng.randint(1, 9))
        ]
        text = rng.choice(["", "", "\b "]) + " ".join(words) + rng.choice(["", "\n\nMore.", ""])
        yield text, rng.randint(2, 27)
    elif name == "ranges":
        yield (
            tuple(rng.randint(-4, 8) for _ in range(rng.randint(0, 11))),
            rng.choice([",", ";"]),
            ":",
            bool(rng.getrandbits(1)),
        )
    elif name == "size":
        base = rng.choice([1, 10, 1000, 1024, 1000**2, 1024**2, 1024**3])
        amount = rng.choice([-1, 1]) * (base + rng.choice([-1, 0, 0, 1, 2, 20, 310]))
        yield (
            amount,
            bool(rng.getrandbits(1)),
            bool(rng.getrandbits(1)),
            rng.choice(["%.1f", "%.2f"]),
        )
    elif name == "windows":
        yield tuple(range(rng.randint(0, 12))), rng.randint(-1, 7), None, rng.randint(0, 6)
    elif name == "batches":
        yield tuple(range(rng.randint(1, 40))), rng.randint(1, 9)
    else:
        raise ValueError(name)


def function(text, name, namespace):
    env = namespace.copy()
    # Only pinned, reviewed upstream functions and the bounded lexical swaps
    # below. No generated strings, model outputs or traces are evaluated here.
    exec(compile(text, "kernel.py", "exec"), env)  # noqa: S102
    return env[name]


def evaluate(fn, args):
    try:
        value = fn(*args)
        if isinstance(value, collections.abc.Iterator):
            value = tuple(value)
        return ("value", value)
    except (ArithmeticError, TypeError, IndexError, ValueError, KeyError, AttributeError) as exc:
        return ("error", type(exc).__name__)


def sites(text):
    """An involution on one operator (or integer) per executable line."""
    rows = text.splitlines(True)
    proposals = {}
    for tok in tokenize.generate_tokens(io.StringIO(text).readline):
        if tok.string not in TOGGLE or tok.type not in (
            tokenize.OP,
            tokenize.NUMBER,
            tokenize.NAME,
        ):
            continue
        i, start = tok.start
        line = rows[i - 1]
        if line.strip().startswith(("while ", "i -=", "def ")):
            continue
        if tok.string in ("+", "-") and line[:start].rstrip().endswith(("(", "[", "=", "<", ">")):
            continue
        priority = int(tok.type == tokenize.NUMBER)
        proposals.setdefault(i, []).append((priority, start))
    return [(i - 1, min(options)[1]) for i, options in proposals.items()]


def flip(text, site):
    line, pos = site
    rows = text.splitlines(True)
    r = rows[line]
    token = next(t for t in sorted(TOGGLE, key=len, reverse=True) if r.startswith(t, pos))
    rows[line] = r[:pos] + TOGGLE[token] + r[pos + len(token) :]
    return "".join(rows)


class Kernel:
    def __init__(self, name):
        row = json.loads(MANIFEST.read_text())[name]
        blob = source(row["url"], row["sha256"], DATA / "kernels" / row["file"])
        text = blob.decode()
        parsed = ast.parse(text)
        self.name = name
        self.fn = row["function"]
        node = next(n for n in parsed.body if isinstance(n, ast.FunctionDef) and n.name == self.fn)
        self.text = "".join(text.splitlines(True)[node.lineno - 1 : node.end_lineno])
        self.env = {
            "datetime": datetime,
            "collections": collections,
            "deque": collections.deque,
            "islice": itertools.islice,
            "chain": itertools.chain,
        }
        if name == "easter":
            self.env["EASTER_WESTERN"] = 3
        if name == "size":
            value = next(
                n.value
                for n in parsed.body
                if isinstance(n, ast.Assign) and n.targets[0].id == "suffixes"
            )
            self.env["suffixes"] = ast.literal_eval(value)
        self.reference = function(self.text, self.fn, self.env)
        rng = random.Random("examples:" + name)
        examples = {}
        while len(examples) < 112:
            args = next(samples(name, rng))
            examples.setdefault(args, evaluate(self.reference, args))
        self.public = list(examples.items())[:48]
        self.private = list(examples.items())[48:]
        self.sites = []
        for site in sites(self.text):
            variant = flip(self.text, site)
            if flip(variant, site) != self.text:
                raise ValueError("non-reversible change")
            try:
                mask = self.measure(variant)
            except SyntaxError:
                continue
            if mask.bit_count() != len(self.public):
                self.sites.append(site)
        self.sites = self.sites[:10]
        if len(self.sites) < 4:
            raise ValueError(f"{name}: insufficient sites {len(self.sites)}")

    def measure(self, text, private=False, indices=None):
        dataset = self.private if private else self.public
        fn = function(text, self.fn, self.env)
        return sum(
            1 << j
            for j in (range(len(dataset)) if indices is None else indices)
            if evaluate(fn, dataset[j][0]) == dataset[j][1]
        )

    def broken(self, seed):
        rng = random.Random(f"faults:{self.name}:{seed}")
        selected = rng.sample(self.sites, min(len(self.sites) - 1, 3 + seed % 2))
        text = self.text
        for site in selected:
            text = flip(text, site)
        return text


def walk(broken, sites, agent, seed, score):
    """Propose locally improved changes. No input identifies the injected sites."""
    rng = random.Random(f"walk:{seed}:{agent}")
    local = sorted(rng.sample(range(48), 12))
    path = []
    current = broken
    best = score(current, indices=local).bit_count()
    for site in rng.sample(sites, min(len(sites), 5)):
        proposed = flip(current, site)
        path.append(proposed)
        quality = score(proposed, indices=local).bit_count()
        if quality > best or (agent % 2 and quality == best and rng.random() < 0.5):
            current = proposed
            best = quality
    return path + [current]
