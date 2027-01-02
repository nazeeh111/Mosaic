"""Turn an ambiguous repair into a concrete choice and a stronger executable contract."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
from pathlib import Path

from quickstart import ROOT, call

BASE = """def total(items: list[int], member: bool):
    return sum(items) + 5
"""
TESTS = """from order import total
import unittest

class Orders(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(total([], False), 0)

    def test_standard(self):
        self.assertEqual(total([40], True), 45)
"""
# Only the reviewer gets this specification. Neither the first repair
# nor the disagreement search has access to this rule.
JUDGE = """from itertools import product
from order import total
for length in range(5):
    for prices in product((0, 1, 7, 43), repeat=length):
        for member in (False, True):
            answer = total(list(prices), member)
            if answer != sum(prices) + (5 if length else 0):
                raise ValueError((prices, member, answer))
"""


def run(root, mosaic):
    repo = root / "store"
    (repo / "tests").mkdir(parents=True)
    src = repo / "order.py"
    src.write_text(BASE)
    (repo / "tests/test_shipping.py").write_text(TESTS)

    def git(*args):
        return call(
            [
                "git",
                "-c",
                "user.name=Demo",
                "-c",
                "user.email=local@localhost",
                "-c",
                "commit.gpgSign=false",
                *args,
            ],
            repo,
        )

    def invoke(*args):
        return json.loads(call([*mosaic, *map(str, args)], ROOT))

    git("init", "-q")
    git("add", ".")
    git("commit", "-qm", "Shipping tests")
    proposal = root / "attempt.patch"
    src.write_text(BASE.replace(" + 5", " + 0"))
    proposal.write_text(git("diff", "--", "order.py"))
    src.write_text(BASE)
    state = root / "search"
    found = invoke("--state", state, "rescue", "--repo", repo, proposal, "--preserve", "--json")
    if not found["audited"] or not found["new_over_failed_pool"] or not found.get("challenge"):
        raise ValueError("expected a new, ambiguous repair")
    print("Both versions failed. The first repair passed twice.")
    print("Keep the agent edit when", found["repair"]["guard"])
    print("The same trace also fits", *found["other_conditions"])
    reply = invoke(*found["challenge"][1:], "--json")
    if reply["basis"] != "passing_programs" or reply["status"] != "difference":
        raise ValueError("expected two passing versions that disagree")
    items, member = reply["arguments"]
    if type(items) is not list or type(member) is not bool:
        raise ValueError("expected a call in the declared domain")
    answers = [option["result"]["returns"] for option in reply["choices"]]
    print(f"Should total({items!r}, {member!r}) return {answers[0]} or {answers[1]}?")
    # Stand in for the maintainer. The intended policy is zero delivery
    # charges for an empty cart, regardless of membership.
    expected = sum(items) + (5 if items else 0)
    (choice,) = [option for option in reply["choices"] if option["result"] == {"returns": expected}]
    print("Reviewer chose", expected, "because only nonempty orders pay for delivery.")
    reviewed = invoke(
        *reply["replay"][1:], "--json", "--accept", choice["id"], "--to", root / "review"
    )
    corrected = reviewed["extension"]["reviewed"]
    if corrected["tree"] == reply["versions"][0] or git("status", "--porcelain"):
        raise ValueError("expected the alternative to win without changing the checkout")
    git("apply", "--check", corrected["path"])
    git("apply", corrected["path"])
    for _ in range(2):
        call([sys.executable, "-B", "-c", JUDGE], repo)
    print("\n" + src.read_text().rstrip())
    print("The reviewed patch passed 682 independent inputs twice.")
    for name, evidence in (("proposal", found), ("question", reply), ("choice", reviewed)):
        (root / (name + ".json")).write_text(json.dumps(evidence, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installed", action="store_true")
    parser.add_argument("--keep", type=Path)
    args = parser.parse_args()
    command = [sys.executable, "-B", "-m", "mosaic"]
    if args.installed:
        if not (exe := shutil.which("mosaic")):
            parser.error("install Mosaic first")
        command = [exe]
    if args.keep:
        args.keep.mkdir(parents=True)
        run(args.keep.resolve(), command)
    else:
        with tempfile.TemporaryDirectory(prefix="mosaic-shipping-") as folder:
            run(Path(folder).resolve(), command)
