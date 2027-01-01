"""The unsuccessful boundary proposals and their negative outcomes stay visible."""

from copy import deepcopy
from unittest import TestCase

from bench import verify_mbpp as prior
from bench.evidence import read, require, sha
from bench.verify_offsets import GRADE, PUBLIC, RESULTS, load, replay, verify


class OffsetStudy(TestCase):
    def test_public_positions_and_repeated_grades(self):
        pub, grade = load(PUBLIC), load(GRADE)
        r = verify(load(prior.PUBLIC), load(prior.SIZES), pub, grade, load(prior.GRADE))
        self.assertEqual(
            (r["counts"]["tasks"], r["counts"]["queries"], r["counts"]["judgments"]), (63, 765, 18)
        )
        self.assertEqual(r["bounds_only_other_only_both"]["lexical"], [0, 1, 4])
        self.assertEqual(r["methods"]["bounds"]["used_failed_change"], 0)
        self.assertEqual(r["methods"]["lexical"]["no_passing_original"], 0)
        self.assertEqual(
            sha(grade), "cbdfebbba27f32ec9c787eb4a3b9182b759a056f1ac16d445530d29d907a785b"
        )

    def test_withdrawing_a_trial_or_nominating_a_failed_program(self):
        key = "397"
        orig = load(prior.PUBLIC)["rows"][key]["info"]
        sizes = load(prior.SIZES)["rows"][key]
        saved = load(PUBLIC)["rows"][key]["plan"]
        for which in ("calls", "branch", "direct"):
            p = deepcopy(saved)
            policy = p["policies"]["bounds"]
            if which == "calls":
                p["calls"].append(p["calls"][0])
            elif which == "branch":
                policy["branch"][1] = policy["branch"][2]
            else:
                policy["direct"] = policy["trials"][0][0]
            with self.assertRaises(ValueError):
                replay(orig, p, sizes)

    def test_passed_upstream_but_disagrees_with_reference(self):
        pub = read(RESULTS / "offset-decimal-public.json")
        grade = read(RESULTS / "offset-decimal-grade.json")
        require(grade["public"] == sha(pub), "wrong nomination")
        self.assertEqual(
            sha(grade), "aadbfea3b5de3a6dfb4874da6b58dc5b09e10c08fc45673e5cbda9870aeb69c2"
        )
        (key,) = grade["outcomes"]
        for name, n in (("lexical", 8), ("bounds", 2)):
            method = pub["methods"][name]
            self.assertEqual(len(method["trials"]), n)
            self.assertEqual([v["tree"] for v in method["confirmations"]], [key, key])
            self.assertTrue(all(v["passed"] == 127 for v in method["confirmations"]))
            self.assertTrue(all(v["passed"] < 127 for v in method["trials"][:-1]))
        result = grade["outcomes"][key]
        self.assertEqual([r["executed"] for r in result["upstream"] if r["passed"]], [6, 6])
        self.assertEqual(result["previous"]["divergent"], 32)
        self.assertEqual(
            sum(result["boundary"][k]["divergent"] for k in ("ordinary", "precise")), 1216
        )

    def test_combination_controls_and_disagreement_tampering(self):
        from bench.verify_choice import verify as recount

        plan = read(RESULTS / "choice-decimal-public.json")
        grade = read(RESULTS / "choice-decimal-grade.json")
        self.assertEqual(
            sha(grade), "9d61ef48aefddb6735bee16ef605eacce13bac286ffde0c7b484c0fe2b8633e9"
        )
        result = recount(plan, grade)
        self.assertEqual(result["calls_in_prior_grids"], 20064)
        self.assertEqual(result["calls_in_fresh_sample"], 8192)
        for case in ("disagreement", "pass", "removed"):
            bad = deepcopy(grade)
            m = bad["methods"]["compose"]
            if case == "pass":
                m["gate"]["inputs"][0]["passed"] = True
            elif case == "disagreement":
                m["fresh"]["divergent"] = 1
            else:
                m["gate"]["confirmations"].pop()
            with self.assertRaises(ValueError):
                recount(plan, bad)

    def test_wider_precision_and_unchanged_archive_denominators(self):
        from bench.composition_scope import REPORT
        from bench.composition_scope import verify as scope
        from bench.limit_screen import verify as screen
        from bench.verify_choice import verify as recount

        public = read(RESULTS / "limit-decimal-public.json")
        grade = read(RESULTS / "limit-decimal-grade.json")
        self.assertEqual(
            sha(grade), "56463afb319d1a172f6509e7fbdb167950d673e0750a7bc5d7ead479519c5a0d"
        )
        r = recount(public, grade)
        self.assertEqual((r["calls_in_prior_grids"], r["calls_in_fresh_sample"]), (28256, 12096))
        record = read(RESULTS / "limit-screen.json")
        self.assertEqual(
            sha(record), "dd1f998d75fbd97c9a5b455435502ae0cc05c8c331c180c10fad696f4c503470"
        )
        self.assertEqual(screen(record), {"tasks": 63, "eligible": 8, "queries": 22, "public": 0})
        panel = scope(read(REPORT))
        self.assertEqual((panel["tasks"], panel["inputs"], panel["unique"]), (22, 279, 225))
        self.assertEqual(panel["possible"], {"11206": {"choice": 8}})

    def test_credit_only_the_supplied_program_and_replay_the_failed_trial(self):
        from bench.verify_choice import verify as recount

        plan = read(RESULTS / "single-decimal-public.json")
        grade = read(RESULTS / "single-decimal-grade.json")
        self.assertEqual(
            sha(grade), "e2950fe5422e4e448569150a6e4f6b83f20f9604cce713dd31187895ce6a89ff"
        )
        result = recount(plan, grade)
        self.assertEqual(len(result["inputs"]), 1)
        self.assertEqual(result["trials"], {"ordinary": 2, "compose": 8})
        plan["methods"]["compose"]["decisions"][-1]["trial"] = 0
        grade["public"] = sha(plan)
        with self.assertRaisesRegex(ValueError, "intervention history"):
            recount(plan, grade)

    def test_single_failure_transfer_includes_all_misses(self):
        from bench.one_failure import verify as score

        a, b = (read(RESULTS / f"one-{phase}.json") for phase in ("public", "grade"))
        self.assertEqual(sha(a), "ff18c3593ff0f3971eebe60b1b643128be4ca2ab4147237cbb23989c9f486f2f")
        self.assertEqual(sha(b), "457894f15752e0fc8861dda101d6e6b5b581cbf6c9b8a60a7daa105b3a21cce0")
        totals, methods = score(a, b)
        self.assertEqual(
            (totals["tasks"], totals["queries"], totals["nominees"], totals["graded"]),
            (17, 540, 1, 2),
        )
        self.assertEqual(methods["compose"]["missed"], 17)
        self.assertEqual(methods["order"]["accepted"], 1)
        b["rows"]["9"]["runs"].pop()
        with self.assertRaisesRegex(ValueError, "repeat count"):
            score(a, b)
