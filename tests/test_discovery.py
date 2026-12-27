from test_engine import Project, tree

from mosaic.engine import recover
from mosaic.execution import discover
from mosaic.workspace import git


class DiscoveryTests(Project):
    def put(self, body):
        tests = self.repo / "tests"
        tests.mkdir(exist_ok=True)
        (tests / "test_values.py").write_text(
            "import unittest\nfrom code_under_test import f\n" + body
        )
        git(self.repo, "add", "tests")
        git(
            self.repo,
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@localhost",
            "commit",
            "-qm",
            "suite",
        )

    def scan(self):
        return discover(
            self.repo, "HEAD", ["code_under_test.py"], "restore values", "tests", "test*.py", 30
        )

    def test_unittest_automatic_contract(self):
        self.put("""class Test(unittest.TestCase):
    def test_a(self):
        print("noise")
        self.assertEqual(f()[0],1)
    def test_b(self):
        with self.subTest():
            self.assertEqual(f()[1],2)
    def test_c(self):
        self.assertEqual(f()[2],0)
""")
        spec = self.scan()
        self.assertEqual(len(spec["probe"]["names"]), 3)
        ledger = self.create(self.root / "scan", spec)
        ledger.record("a", "one", tree(1))
        ledger.record("b", "two", tree(0, 2))
        result, _ = recover(ledger, budget=1)
        self.assertEqual(result["trace"][0]["passed"], 4)
        self.assertTrue(result["new_over_failed_pool"])

    def test_unittest_skip_or_error_not_mislabeled(self):
        for action in ["self.skipTest('missing')", "raise ValueError('broken')"]:
            self.put(
                "class Test(unittest.TestCase):\n    def test_problem(self):\n        "
                + action
                + "\n"
            )
            with self.assertRaisesRegex(ValueError, "discovery failed"):
                self.scan()
