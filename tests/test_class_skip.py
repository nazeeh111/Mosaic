import unittest

from bench.partition_driver import run_suite
from bench.verify_fresh import verify_grade


class ClassSkips(unittest.TestCase):
    def test_class_skip_is_not_a_pass_or_a_missing_method(self):
        class NoBackend(unittest.TestCase):
            @classmethod
            def setUpClass(cls):
                raise unittest.SkipTest("no backend")

            def test_left(self):
                self.fail()

            def test_right(self):
                self.fail()

        class Normal(unittest.TestCase):
            def test_ran(self):
                self.assertEqual(2 + 2, 4)

            @unittest.skip("no feature")
            def test_skipped(self):
                self.fail()

        suite = unittest.TestSuite(
            [unittest.defaultTestLoader.loadTestsFromTestCase(c) for c in (NoBackend, Normal)]
        )
        plan = {"names": [str(t) for group in suite for t in group]}
        result = run_suite(plan, suite, None)
        self.assertEqual(len(result["skipped"]), 3)
        self.assertEqual(len(result["passed"]), 1)
        self.assertEqual(len(result["class_skips"]), 1)
        row = {**result, "elapsed": 0, "seconds": 0, "cpu": 0}
        self.assertIsNone(verify_grade(row, {**plan, "targets": plan["names"][:1]}))

    def test_failed_class_setup_does_not_become_a_skip(self):
        class Broken(unittest.TestCase):
            @classmethod
            def setUpClass(cls):
                raise RuntimeError("setup failed")

            def test_first(self):
                self.fail()

        suite = unittest.defaultTestLoader.loadTestsFromTestCase(Broken)
        with self.assertRaises(ValueError):
            run_suite({"names": [str(t) for t in suite]}, suite, None)
