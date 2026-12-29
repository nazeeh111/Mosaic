"""Check fallback extraction, false agreement and source provenance without native dependencies."""

import unittest

from bench.evidence import sha
from bench.fallback import discover, proposals
from bench.fallback_trial import one


def implementation(expr, extra=""):
    return {
        "entry.py": f"class Row:\n    @property\n    def label(self):\n        {expr}\n" + extra
    }


BASE = implementation("return self.default")
ACCESS = 'self.values.get("κ")'
FIRST = implementation(f"return {ACCESS} or self.default")
SECOND = implementation(
    f"choice = {ACCESS}\n        if choice:\n            return choice\n        return self.default"
)
THIRD = implementation('return self.values.get("κ", self.default)')
EXPECTED = implementation("return " + ACCESS)


def archive(*trees):
    return {sha(t): t for t in trees}


class FallbackRule(unittest.TestCase):
    def test_diverse_wrappers_and_single_donor_tie(self):
        cohort = archive(FIRST, SECOND, THIRD)
        ((candidate, proof),) = proposals(BASE, cohort)
        self.assertEqual(candidate, EXPECTED)
        self.assertEqual(set(proof["support"]), set(cohort))
        self.assertEqual(
            {s[0] for s in proof["support"].values()}, {"assignment", "boolean", "argument"}
        )
        self.assertFalse(proof["support"][proof["source"]][2])
        self.assertEqual(list(proposals(BASE, archive(THIRD, SECOND, FIRST))), [(candidate, proof)])
        self.assertEqual(list(one(BASE, archive(FIRST))), [(candidate, {"source": sha(FIRST)})])
        self.assertNotIn(sha(candidate), cohort)

    def test_no_vote_from_other_paths_unbound_names_or_duplicate_shapes(self):
        for other in [
            implementation(f"return {ACCESS} or self.default", "\n"),
            implementation('return other.get("κ") if self.active else self.default'),
            implementation(
                f"if self.active:\n            return {ACCESS}\n        return self.other"
            ),
            {"entry.py": "if [\n"},
            {"other.py": SECOND["entry.py"], "entry.py": BASE["entry.py"]},
            {"entry.py": SECOND["entry.py"].replace("class Row", "class Order")},
            {"entry.py": SECOND["entry.py"].replace("label(self)", "label(self, extra)")},
            {"entry.py": SECOND["entry.py"] + SECOND["entry.py"]},
        ]:
            with self.subTest(other=other):
                self.assertFalse(list(proposals(BASE, archive(FIRST, other))))
        self.assertFalse(list(proposals(BASE, archive(FIRST))))
        self.assertFalse(list(proposals(BASE, archive(FIRST, SECOND, EXPECTED))))

    def test_different_values_cannot_win_by_sharing_a_wrapper(self):
        other = implementation('return self.values.get("z") if self.online else self.default')
        self.assertFalse(list(proposals(BASE, archive(FIRST, other))))
        self.assertEqual(len(list(discover(BASE, archive(FIRST, other)))), 2)

    def test_two_return_paths_and_non_ascii_locations(self):
        branch = implementation(
            f"if self.active:\n            return {ACCESS}\n        return self.default"
        )
        conditional = implementation(f"return {ACCESS} if self.online else self.default")
        ((candidate, evidence),) = proposals(BASE, archive(branch, conditional))
        self.assertEqual(candidate, EXPECTED)
        self.assertEqual(evidence["term"], sha(ACCESS.encode()))


class Receipt(unittest.TestCase):
    def test_distinct_shared_costs_and_single_donor_tie(self):
        from bench.fallback_verify import verify_views

        report = verify_views()
        self.assertEqual(
            [m for m, v in report["methods"].items() if v["pass"]], ["agreement", "single"]
        )
        self.assertEqual(sum(report["grid"]["counts"].values()), 1536)
        self.assertEqual(report["grid"]["missing"], ["disabled"])

    def test_drop_a_witness_or_fail_a_replay(self):
        from bench.fallback_verify import GRID, PUBLIC, SCREEN, read_gz, verify_grid, verify_public

        trial, grid, screen = map(read_gz, (PUBLIC, GRID, SCREEN))
        best = trial["methods"]["agreement"]["best"]
        trial["confirm"][best]["result"][0] ^= 64
        with self.assertRaisesRegex(ValueError, "replay"):
            verify_public(trial, grid, screen)
        grid["direct"]["1"] = "absent"
        with self.assertRaisesRegex(ValueError, "disabled"):
            verify_grid(grid)


class IndependentGrade(unittest.TestCase):
    def test_all_donors_and_both_fresh_applications(self):
        from bench.fallback_verify import GATE, PUBLIC, read_gz, verify_grade

        grade = read_gz(GATE)
        result = verify_grade(read_gz(PUBLIC), grade)
        self.assertEqual(len(result["scores"]), 14)
        self.assertEqual(result["scores"]["donor-1"], [17, 30, 1])
        self.assertEqual(result["scores"]["proposal-1"], [26, 360, 9])
        self.assertEqual(result["scores"]["proposal-2"], [26, 360, 9])

    def test_no_hidden_donor_or_changed_grade(self):
        from bench.fallback_verify import GATE, PUBLIC, read_gz, verify_grade

        trial = read_gz(PUBLIC)
        for corruption in ("donor", "identity", "blind", "patch", "time"):
            grade = read_gz(GATE)
            row = grade["results"]["proposal-2"]
            if corruption == "donor":
                del grade["results"]["donor-2"]
            elif corruption == "identity":
                row["tree"] = trial["base"]
            elif corruption == "patch":
                row["patch"] = "0" * 64
            elif corruption == "blind":
                row["blind"]["passed"] = 8
            else:
                row["total"] = [0, 0]
            with self.subTest(corruption=corruption), self.assertRaises(ValueError):
                verify_grade(trial, grade)
