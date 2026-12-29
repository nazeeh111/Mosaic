"""Cross a function boundary only through an observed operation, then test the result."""

import json
import unittest

from test_engine import Project

from mosaic.audit import audit
from mosaic.composition import MAX_PROPOSALS, proposals
from mosaic.control import certify, reproduce
from mosaic.edits import Space
from mosaic.engine import recover, solve
from mosaic.workspace import digest


def unit(text):
    return {"unit.py": text}


def table(a, b, base=None):
    return Space(unit(base), [unit(a), unit(b)], compose=True)


HEADER = "def first(values, count):\n"
LEFT = HEADER + "    return sorted(values)[:count]\n"
RIGHT = HEADER + "    if count < 0:\n        return []\n    return values[:count]\n"
GOOD = RIGHT.replace("return values[:count]", "return sorted(values)[:count]")


class CompositionTests(unittest.TestCase):
    def test_new_file_conflict_and_real_verdict(self):
        space = table(LEFT, RIGHT)
        a, b = space.originals
        self.assertFalse(space.valid(a | b))
        variants = {site["kind"]: b for b, site in space.compositions.items()}
        self.assertEqual(set(variants), {"guard", "normalize"})
        item = variants["guard"]
        self.assertEqual(space.render(item), unit(GOOD))
        self.assertEqual(space.inputs(item), a | b)
        self.assertFalse(space.valid(a | item))
        self.assertFalse(space.valid(b | item))
        self.assertFalse(Space(unit(None), [unit(LEFT), unit(RIGHT)]).compositions)
        other = space.render(variants["normalize"])["unit.py"]
        self.assertIn("values = sorted(values)", other)
        values = {None: 0, LEFT: 3, RIGHT: 5, GOOD: 1, other: 2}

        def search(budget):
            return solve(
                space,
                ["ordinary", "sort", "negative"],
                lambda tree, role: {"passed": values[tree["unit.py"]]},
                budget=budget,
            )

        self.assertEqual(search(0)["attempts"], 0)
        failure = search(2)
        self.assertEqual(failure["status"], "exhausted")
        self.assertIsNone(failure["winner"])
        first_try = next(r for r in failure["trace"] if r["role"] == "search")
        self.assertEqual((first_try["mask"], first_try["decision"]["joint"]), (item, 7))
        self.assertEqual(first_try["passed"], 1)
        values[GOOD] = 7
        success = search(1)
        self.assertEqual(success["winner"], item)
        self.assertEqual(success["trace"][-1]["decision"]["arm"], "compose")
        self.assertNotIn(item, dict(proposals(space, {a: 5, b: 5}, 7)))
        self.assertFalse(list(proposals(space, {a: 5}, 7)))

    def test_exact_byte_spans_and_a_strictness_change(self):
        prefix = 'def enough(μ, limit):\r\n    """μ"""\r\n'
        suffix = "\r\nCONSTANT = 1\r\n"
        base = prefix + "    return False\r\n" + suffix
        first = prefix + "    return all(x <= limit for x in μ)\r\n" + suffix
        second = prefix + "    return μ[-1] < limit\r\n" + suffix
        space = table(first, second, base)
        expected = first.replace(" <= ", " < ")
        (bit,) = [b for b in space.compositions if space.render(b) == unit(expected)]
        site = space.compositions[bit]
        self.assertEqual(site["kind"], "bound")
        self.assertEqual(site["anchor"], space.originals[0])
        self.assertTrue(site["origins"] & space.originals[1])
        self.assertFalse(space.inputs(bit) & bit)
        self.assertNotIn(bit, space.originals)

    def test_overwritten_operator_nominates_without_claiming_a_second_contributor(self):
        def fn(expr):
            return unit(f"def f(x, y, limit):\n    return {expr}\n")

        base = fn("x > limit")
        versions = [fn("x <= limit"), fn("y < limit")]
        target = fn("x < limit")
        space = Space(base, versions, compose=True)
        legacy = Space(base, versions, compose=True, composition_version=1)
        (mask,) = [b for b in space.compositions if space.render(b) == target]
        a, b = space.originals
        self.assertEqual(space.compositions[mask]["overwritten"], a)
        self.assertEqual(space.render(space.inputs(mask)), target)
        self.assertFalse(space.inputs(mask) & ~b)
        self.assertEqual(space.items, legacy.items)
        self.assertEqual(legacy.inputs(mask), space.inputs(mask) | a)
        self.assertNotIn("overwritten", legacy.compositions[mask])

    def test_operator_replacement_preserves_the_rest_of_the_host(self):
        def fn(expr):
            return unit(f"def f(x, y, z, limit):\n    return {expr}\n")

        base = fn("x > limit")
        changed = fn("z <= limit")
        other = fn("y < limit")
        space = Space(base, [changed, other], compose=True)
        (mask,) = [b for b in space.compositions if space.render(b) == fn("z < limit")]
        host, donor = space.originals
        source = space.inputs(mask)
        self.assertTrue(source & host and source & donor)
        self.assertEqual(space.render(source), space.render(mask))

    def test_normalization_before_a_different_operation(self):
        head = 'def key(word):\n    "public"\n'
        base = head + "    return word\n"
        publisher = head + "    return 'x' + word.lower()\n"
        consumer = head + "    return word[:4]\n"
        space = table(consumer, publisher, base)
        (bit,) = space.compositions
        self.assertEqual(
            space.render(bit), unit(head + "    word = word.lower()\n    return word[:4]\n")
        )
        self.assertEqual(space.compositions[bit]["kind"], "normalize")

    def test_refuse_different_contracts_unchanged_guards_and_malformed_inputs(self):
        # Isolate the guard transfer. The sorting in LEFT is independently
        # transferable in the reverse direction.
        plain = LEFT.replace("sorted(values)", "values[::-1]")
        for peer in (
            RIGHT.replace("values", "other"),
            "@outer\n" + RIGHT,
            RIGHT + "SENTINEL=1\n",
            "bad[",
            RIGHT.replace("count < 0", "missing"),
            RIGHT.replace("return []", "pass"),
        ):
            with self.subTest(peer=peer):
                self.assertFalse(table(plain, peer).compositions)
        base = RIGHT.replace("values[:count]", "None")
        self.assertFalse(table(plain, RIGHT, base).compositions)
        with_answer = Space(unit(None), [unit(LEFT), unit(RIGHT), unit(GOOD)], compose=True)
        self.assertNotIn(unit(GOOD), [with_answer.render(b) for b in with_answer.compositions])

    def test_no_crossing_unknown_files_or_more_than_the_cap(self):
        source = unit(None) | {"other": None}
        donors = [unit(LEFT) | {"other": None}, unit(RIGHT) | {"other": "other"}]
        self.assertFalse(Space(source, donors, compose=True).compositions)
        versions = [
            unit(HEADER + f"    if count == {n}:\n        return []\n    return values[{n}:]\n")
            for n in range(12)
        ]
        s = Space(unit(None), versions, compose=True)
        self.assertEqual(len(s.compositions), MAX_PROPOSALS)
        self.assertEqual(len({s.render(b)["unit.py"] for b in s.compositions}), MAX_PROPOSALS)
        self.assertTrue(all(s.inputs(b).bit_count() == 2 for b in s.compositions))

    def test_rebinding_cannot_provide_an_input_operation(self):
        head = "def value(text):\n"
        first = head + "    return text[:3]\n"
        for other in (
            "    return [text.lower() for text in text]\n",
            "    import os as text\n    return text.lower()\n",
            "    from os import name as text\n    return text.lower()\n",
            "    try:\n        return None\n    except ValueError as text:\n        return text.lower()\n",
            '    match "HEL":\n        case text:\n            return text.lower()\n',
            '    match {"x":"HEL"}:\n        case {"x":text}:\n            return text.lower()\n',
            '    match ["HEL"]:\n        case [*text]:\n            return text.lower()\n',
            "    match {}:\n        case {**text}:\n            return text.lower()\n",
            "    text = text[1:]\n    return text.lower()\n",
            "    def helper(text):\n        return text.lower()\n    return helper(text)\n",
        ):
            with self.subTest(other=other):
                self.assertFalse(table(first, head + other).compositions)

    def test_detached_guard_uses_the_effective_scope_in_both_implementations(self):
        header = "def crop(text):\n"
        guard = header + "    if len(text) == 0:\n        return None\n    return text\n"
        first = header + "    return text[:3]\n"
        self.assertTrue(table(first, guard).compositions)
        for assign in ("len = 3", "import os as len", "from os import name as len"):
            shadow = header + f"    {assign}\n    return text[:len]\n"
            self.assertFalse(table(shadow, guard).compositions)
            self.assertFalse(
                table(
                    first, guard.replace("    return text\n", f"    {assign}\n    return text\n")
                ).compositions
            )
        prefix = "len = 3\n"
        self.assertFalse(
            table(prefix + first, prefix + guard, prefix + header + "    pass\n").compositions
        )
        escaped = (
            header
            + "    if text:\n        i = 2\n    if i:\n        return [i for i in text]\n    return text\n"
        )
        self.assertFalse(table(first, escaped).compositions)
        inside = header + "    if text:\n        return [i for i in text]\n    return None\n"
        self.assertTrue(table(first, inside).compositions)

    def test_oversized_integer_does_not_abort_composition(self):
        header = "def crop(text):\n"
        left = header + "    return text[:3]\n"
        right = header + "    return text < 0x" + "f" * 3600 + "\n"
        self.assertFalse(table(left, right).compositions)
        self.assertFalse(table(right, right.replace("<", "<=")).compositions)


PROBE = """import json
from pathlib import Path
checks=dict.fromkeys(['ordinary','sort','negative'],False)
if Path("unit.py").is_file():
    from unit import first
    checks['ordinary']=first([2,3],1)==[2]
    checks['sort']=first([3,1,2],2)==[1,2]
    checks['negative']=first([1,2,3],-1)==[]
print(json.dumps(checks))
"""
GATE = """from unit import first
from itertools import permutations
for seq in permutations(range(4)):
    for n in range(-5,6):
        assert first(list(seq),n)==list(range(min(4,max(0,n))))
"""


class ComposedProject(Project):
    def test_audited_replay_attribution_and_certification(self):
        shared = {
            "version": 1,
            "paths": ["unit.py"],
            "goal": "Choose the smallest nonnegative number of entries",
        }
        spec = {
            **shared,
            "probe": {"names": ["ordinary", "sort", "negative"], "argv": ["{python}", "-c", PROBE]},
        }
        ledger = self.create(self.root / "combined", spec)
        ledger.record("a", "terminal", unit(LEFT))
        ledger.record("b", "discarded", unit(RIGHT))
        miss, earlier = recover(ledger, budget=4)
        self.assertEqual(miss["status"], "exhausted")
        self.assertNotIn("compositions", miss)
        self.assertTrue(audit(ledger, earlier / "report.json")["consistent"])
        reproduce(ledger, earlier / "next.json")
        result, folder = recover(ledger, budget=1, compose=True, reuse=True)
        self.assertTrue(result["new_over_failed_pool"] and result["cross_run_required"])
        self.assertEqual(result["attempts"], 1)
        self.assertEqual(result["tree"], digest(unit(GOOD)))
        self.assertEqual(result["cost"]["recovery_model_calls"], 0)
        path = folder / "report.json"
        self.assertTrue(audit(ledger, path)["decision_replay"])
        gate = {**shared, "checks": {"grid": ["{python}", "-c", GATE]}}
        receipt = certify(ledger, path, gate)
        self.assertTrue(receipt["new_over_failed_pool"])
        self.assertEqual(set(receipt["contributors"]["by_run"]), {"a", "b"})
        self.assertTrue(receipt["contributors"]["minimum_cardinality"])
        self.assertTrue(audit(ledger, earlier / "report.json")["consistent"])
        for issue in ("line", "version", "source"):
            with self.subTest(issue=issue):
                bad = json.loads(path.read_bytes())
                site = bad["compositions"][str(result["winner"])]
                if issue == "line":
                    site["from"] += 1
                elif issue == "version":
                    bad["composition_version"] = True
                else:
                    site["anchor"] = float(site["anchor"])
                altered = folder.parent / digest(bad)[:20]
                altered.mkdir()
                (altered / "report.json").write_text(json.dumps(bad))
                with self.assertRaisesRegex(ValueError, "composition origins"):
                    audit(ledger, altered / "report.json")
