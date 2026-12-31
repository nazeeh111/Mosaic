"""A transfer panel of changed CPython functions. Read only the pinned standard library."""

from __future__ import annotations

import importlib
import inspect
import random
import sys
import sysconfig
from pathlib import Path

from .evidence import require, sha
from .kernels import Kernel, evaluate, flip, sites

MODULES = {
    "calendar": ("timegm", "071c962f9000d42c565b92bae4063e1b7f615ae2db4f574e7c682c41f99c5146"),
    "statistics": ("quantiles", "b7558385a2005432c0ae74a222866316bf4f9c3ed448555659e7014b1077173a"),
    "colorsys": ("rgb_to_hls", "65e3dfbf7bad61d4d7d7731a69dd7e75a347fd350d91327a51010a94e6fd2f1d"),
    "heapq": ("nsmallest", "f2d644de141a488db66fc13608a794ef5f2d33162299f6751ea92c3cb0b4c9ea"),
    "difflib": (
        "_format_range_context",
        "dcf149dea54bce852505d29a195a179402197cef77ac31b467027a2a56265af5",
    ),
    "fractions": (
        "_round_to_exponent",
        "7a95f1c506c9ac4b2277df5f2bdd9d61cc67b520c45021a5a961939770221ef6",
    ),
    "ntpath": ("join", "bf16566322f41f7052b7516fb684b2d64a437b39f5bbd21731b1bda1697d1a2e"),
    "pydoc": ("cram", "ac7ccc396c4693f08b0a20211f833435005b8d23df8ee1b93a1a18ea1b9835cc"),
    "pprint": (
        "_wrap_bytes_repr",
        "0b807d4a62c4292ead5b64e1b455f98b0ba225667ff3ee74bd7e0b873620402d",
    ),
    "enum": ("_is_sunder", "fd23a7598fa1104ef892abcd4154d3627283e6361eb7a91cd11dc4a7b6fb3a93"),
}
SEEDS = range(412101, 412113)


def sample(name, r):
    def numbers():
        return tuple(r.randint(-20, 20) for _ in range(r.randint(1, 12)))

    if name == "calendar":
        return (
            (
                r.randint(1950, 2100),
                r.randint(1, 12),
                r.randint(1, 28),
                r.randrange(24),
                r.randrange(60),
                r.randrange(60),
                0,
                0,
                0,
            ),
        )
    if name == "statistics":
        return (numbers(),)
    if name == "colorsys":
        return tuple(r.randrange(21) / 20 for _ in range(3))
    if name == "heapq":
        return r.randint(0, 9), numbers()
    if name == "difflib":
        start = r.randrange(100)
        return start, start + r.choice((0, 1, 2, 3, 10, 22))
    if name == "fractions":
        return (
            r.randint(-1000, 1000),
            r.randint(1, 20),
            r.choice((-2, -1, 0, 0, 1, 2)),
            r.choice((True, False)),
        )
    if name == "ntpath":
        return tuple(
            r.choice(
                ("a", "b/", "c\\", "C:", "c:foo", "D:\\b", "\\folder", "", "/", "//server/share")
            )
            for _ in range(r.randint(2, 4))
        )
    if name == "pydoc":
        return "".join(r.choices("azb αΓ", k=r.randint(2, 40))), r.randint(5, 16)
    if name == "pprint":
        return r.randbytes(r.randint(4, 32)), r.randint(6, 42), r.randrange(5)
    if name == "enum":
        core = "".join(r.choices("axYZ_", k=r.randint(1, 9)))
        return (r.choice(("_", "__", "")) + core + r.choice(("_", "__", "")),)
    raise KeyError(name)


def cases(name, count):
    rng = random.Random("record-v1:" + name)
    seen = {}
    for _ in range(10_000):
        seen[sample(name, rng)] = None
        if len(seen) == count:
            return list(seen)
    raise ValueError(name)


class Library(Kernel):
    def __init__(self, name, *, grade=False):
        require(
            sys.implementation.name == "cpython" and sys.version_info[:3] == (3, 14, 7),
            "use CPython 3.14.7",
        )
        self.name = name
        self.fn, expected = MODULES[name]
        path = Path(sysconfig.get_path("stdlib"), name + ".py")
        require(sha(path.read_bytes()) == expected, "changed source " + name)
        module = importlib.import_module(name)
        require(path.samefile(module.__file__), "wrong library")
        self.reference = getattr(module, self.fn)
        self.text = inspect.getsource(self.reference)
        require(self.text in path.read_text(), "source mismatch")
        self.env = vars(module)
        samples = [(x, evaluate(self.reference, x)) for x in cases(name, 112 if grade else 48)]
        require(all(v[0] == "value" for _, v in samples), "bad reference")
        self.public, self.private = samples[:48], samples[48:]
        self.sites = []
        for site in sites(self.text):
            variant = flip(self.text, site)
            require(flip(variant, site) == self.text, "reversibility")
            try:
                if self.measure(variant).bit_count() != 48:
                    self.sites.append(site)
            except SyntaxError:
                continue
        self.sites = self.sites[:10]
