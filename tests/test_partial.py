"""Verify the published follow-ups without importing the search or the tested framework."""

import unittest
from collections import Counter, defaultdict

from bench.verify_transfer import RESULTS, convert, digest, rows, trial, verify


def read(name):
    import json

    return json.loads((RESULTS / f"{name}.json").read_bytes())


class PartialStudy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = {
            item["case"]: convert(item, encode=False) for item in rows(RESULTS / "partial.jsonl")
        }

    def test_each_assignment_is_charged_with_unknowns_and_failures(self):
        totals = verify(RESULTS / "partial.jsonl", partial=True)
        self.assertEqual(len(self.data), 12)
        self.assertEqual(sum(r["calls"] for r in self.data.values()), 711)
        self.assertEqual(
            {k for k, r in self.data.items() if r["status"] == "unscored"}, {"13212", "11477"}
        )
        self.assertEqual(
            sum(len(r.get("result", {}).get("inputs", [])) for r in self.data.values()), 110
        )
        self.assertEqual(len(totals), 7)
        self.assertEqual(sum(t["novel"] for t in totals.values()), 1)
        self.assertEqual(totals["pool/adaptive"]["novel"], 1)
        self.assertEqual(totals["pool/adaptive"]["extra"], 73)
        self.assertEqual(totals["pool/transfer"]["extra"], 3)
        self.assertEqual(totals["pool/transfer"]["profiling"], 120)
        self.assertEqual({v["tasks"] for v in totals.values()}, {10})
        self.assertFalse(self.data["16263"]["result"]["pool"]["adaptive"]["all_failed"])
        extra = rows(RESULTS / "partial-rechecks.jsonl")
        self.assertEqual([x["status"] for x in extra], ["unscored", "scored", "scored"])
        costs = defaultdict(Counter)
        for c in extra[1:]:
            convert(c, encode=False)
            r = c.pop("result")
            c["status"] = "ready"
            trial(r, c, costs, partial=True)
        self.assertEqual(sum(x["answers"] for x in costs.values()), 0)
        self.assertEqual({v["tasks"] for v in costs.values()}, {2})

    def test_independent_sqlite_results_distinguish_merged_filter_from_reference(self):
        c = self.data["14140"]
        r = c["result"]
        t = read("conditions")
        self.assertEqual(digest(r), t["trial"])
        self.assertEqual(len(c["full"]), 205)
        self.assertEqual(len(t["direct"]), 48)
        self.assertEqual(len(t["methods"]), 5)
        self.assertEqual(len(r["inputs"]), 8)
        for key in r["inputs"]:
            self.assertEqual(sum(r["evidence"]["gate-" + key]["passed"].values()), 203)
        runs = t["runs"]
        self.assertEqual(runs["recovered"]["tree"], r["pool"]["adaptive"]["answer"])
        self.assertEqual(runs["recovered"]["observations"], runs["repeat"]["observations"])
        self.assertEqual(len(runs["recovered"]["differences"]), 40)
        self.assertEqual(len(runs["submitted"]["differences"]), 40)
        self.assertEqual(len(runs["base"]["differences"]), 100)
        for name in ("reference", "reference-repeat"):
            self.assertFalse(runs[name]["differences"])
        for name, v in runs.items():
            outcomes = {}
            for k, direct in t["direct"].items():
                outputs = {m: v["differences"].get(k + "/" + m, direct) for m in t["methods"]}
                outcomes[k] = {
                    "direct": direct,
                    "canonical": k not in v["shapes"],
                    "results": outputs,
                }
            self.assertEqual(digest(outcomes), v["observations"], name)

    def test_simpler_alternatives_and_unavailable_grades(self):
        for case, size, clean, git_count, drop_count, missing in [
            ("13406", 7, 26, 13, 13, 2),
            ("14140", 8, 32, 16, 9, 4),
        ]:
            data = read("alternatives-" + case)
            syntax = read("syntax-" + case)
            plan = data["plan"]
            methods = plan["methods"]
            trial = self.data[case]["result"]
            self.assertEqual(plan["source"], digest(trial))
            self.assertEqual(plan["inputs"], size)
            self.assertEqual(data["recovery_model_calls"], 0)
            self.assertEqual(methods["git"]["clean"], clean)
            self.assertEqual(methods["git"]["conflicting"] + clean, size * (size - 1))
            self.assertEqual(len(methods["git"]["proposals"]), git_count)
            self.assertEqual(len(methods["drop"]["proposals"]), drop_count)
            self.assertEqual(methods["tokens"]["proposals"], [])
            self.assertEqual(methods["lines"]["proposals"], [])
            self.assertFalse(any(m["truncated"] for m in methods.values()))
            keys = [key for m in methods.values() for key in m["proposals"]]
            self.assertCountEqual(keys, data["records"].keys())
            self.assertTrue(set(keys).isdisjoint([trial["base"], *trial["inputs"]]))
            self.assertEqual(syntax["source"], digest(data))
            self.assertEqual(syntax["errors"][trial["base"]], [])
            unknown = set()
            winners = []
            for key, record in data["records"].items():
                self.assertEqual(key, record["tree"])
                failures = record["trial"]["failed"]
                self.assertEqual("repeat" in record, failures == [])
                if failures is None:
                    unknown.add(key)
                    self.assertIn(key, methods["drop"]["proposals"])
                    self.assertIn(syntax["errors"][key][0][2], ("SyntaxError", "IndentationError"))
                elif not failures:
                    self.assertEqual(record["repeat"]["failed"], [])
                    self.assertEqual(syntax["errors"][key], [])
                    winners.append(key)
                else:
                    self.assertTrue(set(failures) <= set(self.data[case]["full"]))
            self.assertEqual(len(unknown), missing)
            self.assertEqual(len(winners), 1)
            self.assertEqual(set(syntax["errors"]), {trial["base"], *winners, *unknown})
            if case == "13406":
                self.assertEqual(winners[0], methods["assignment"]["proposals"][4])
                self.assertEqual(winners[0], read("query-retest")["answer"])
            else:
                self.assertIn(winners[0], methods["drop"]["proposals"])
                self.assertEqual(winners[0], read("conditions-nested")["runs"]["drop"]["tree"])

    def test_branch_experiment_keeps_all_failures_and_charges(self):
        results = rows(RESULTS / "branches.jsonl")
        self.assertEqual(len(results), 12)
        cases = set()
        successes = Counter()
        attempts = Counter()
        unavailable = Counter()
        for result in results:
            if result["status"] == "unscored":
                self.assertEqual(self.data[result["case"]]["status"], "unscored")
                cases.add(result["case"])
                continue
            plan = result["plan"]
            case = plan["case"]
            cases.add(case)
            control = self.data[case]
            trial = control["result"]
            self.assertEqual(result["recovery_model_calls"], 0)
            self.assertEqual(plan["trial"], digest(trial))
            original = [
                trial["evidence"]["gate-" + tree] for tree in [trial["base"], *trial["inputs"]]
            ]
            evidence = result["evidence"]
            consumed = set()
            for method in ("static", "localized"):
                run = result["methods"][method]
                probes = []
                grades = original.copy()
                answer = None
                self.assertLessEqual(len(plan["options"][method]), 4)
                for item in plan["options"][method]:
                    tree = item["tree"]
                    self.assertNotIn(tree, [trial["base"], *trial["inputs"]])
                    if method == "localized":
                        support = set(item["decision"]["support"])
                        self.assertTrue(support <= set(trial["inputs"]))
                        self.assertGreaterEqual(len(support), 2)
                    observed = evidence["probe-" + tree]
                    probes.append(observed)
                    consumed.add("probe-" + tree)
                    if observed["passed"] is None:
                        unavailable[method] += 1
                    else:
                        self.assertEqual(sorted(observed["passed"]), control["public"])
                        if all(observed["passed"].values()):
                            answer = item
                            break
                attempts[method] += len(probes)
                self.assertEqual(
                    run["trace"], [x["tree"] for x in plan["options"][method][: len(probes)]]
                )
                self.assertEqual(run["answer"], answer)
                if answer:
                    self.assertEqual(case, "14140")
                    self.assertEqual(
                        answer["tree"], read("conditions-repaired")["runs"]["revised"]["tree"]
                    )
                    self.assertTrue(
                        all(x["passed"] and not all(x["passed"].values()) for x in original)
                    )
                    for phase in ("gate-", "repeat-"):
                        key = phase + answer["tree"]
                        measured = evidence[key]
                        consumed.add(key)
                        self.assertEqual(sorted(measured["passed"]), control["full"])
                        self.assertTrue(all(measured["passed"].values()))
                        grades.append(measured)
                    successes[method] += 1
                self.assertEqual(run["novel"], bool(answer))
                for name, data in (("probes", probes), ("grades", grades)):
                    self.assertEqual(run[name]["calls"], len(data))
                    for field in ("cpu", "seconds"):
                        self.assertAlmostEqual(run[name][field], sum(x[field] for x in data))
            self.assertEqual(consumed, set(evidence))
        self.assertEqual(cases, self.data.keys())
        self.assertEqual(attempts, {"localized": 1, "static": 35})
        self.assertEqual(unavailable, {"static": 2})
        self.assertEqual(successes, {"localized": 1, "static": 1})

    def test_sqlite_diagnostics_reconstruct_every_observation(self):
        trial = self.data["14140"]["result"]
        first = read("conditions-repaired")
        dropped = read("conditions-deletion")
        nested = read("conditions-nested")
        self.assertEqual(first["direct"], dropped["direct"])
        self.assertEqual(first["runs"]["revised"]["tree"], nested["runs"]["revised"]["tree"])
        self.assertEqual(dropped["runs"]["revised"]["tree"], nested["runs"]["drop"]["tree"])
        self.assertNotEqual(nested["runs"]["revised"]["tree"], nested["runs"]["reference"]["tree"])
        for key, values in nested["direct"].items():
            width, _, _, negated = key.split("/")
            expected = [n for n in range(1, 7) if (n > int(width)) != bool(int(negated))]
            self.assertEqual(values, expected)
        for receipt in (first, dropped, nested):
            self.assertEqual(receipt["trial"], digest(trial))
            self.assertEqual(len(receipt["direct"]), 48)
            self.assertEqual(len(receipt["methods"]), 5)
            runs = receipt["runs"]
            for name, row in runs.items():
                if name.endswith("-repeat"):
                    self.assertEqual(
                        row["observations"], runs[name.removesuffix("-repeat")]["observations"]
                    )
                if name.startswith(("revised", "reference")):
                    self.assertFalse(row["differences"])
                    self.assertFalse(row["shapes"])
                if name.startswith("drop"):
                    self.assertEqual(len(row["differences"]), 12)
                    self.assertEqual(len(row["shapes"]), 4)
                    self.assertEqual({k.split("/")[0] for k in row["differences"]}, {"2"})
                    self.assertTrue(
                        all(v == {"exception": "TypeError"} for v in row["differences"].values())
                    )
                observations = {}
                for k, direct in receipt["direct"].items():
                    results = {
                        m: row["differences"].get(k + "/" + m, direct) for m in receipt["methods"]
                    }
                    observations[k] = {
                        "direct": direct,
                        "canonical": k not in row["shapes"],
                        "results": results,
                    }
                self.assertEqual(digest(observations), row["observations"], name)

    def test_cli_replays_on_both_query_issues(self):
        for name, case, gate, count in (
            ("query-replay", "13406", 37, 1),
            ("filter-cli", "14140", 207, 8),
        ):
            replay = read(name)
            control = self.data[case]
            pool = control["result"]
            self.assertEqual(replay["case"], "django__django-" + case)
            self.assertEqual(replay["attempt"]["distinct"], count)
            self.assertTrue(replay["audited"] and replay["novel"])
            self.assertEqual(replay["cost"]["recovery_model_calls"], 0)
            self.assertEqual(replay["cost"]["profiles"], 1)
            self.assertEqual(replay["cost"]["profile_errors"], 0)
            self.assertEqual(replay["cost"]["test_processes"], count + 5)
            commands = replay["cli_seconds"]
            self.assertGreaterEqual(commands["recover"][0], replay["recovery_s"])
            self.assertGreaterEqual(
                commands["certify"][0], sum(x["seconds"] for x in replay["gate"])
            )
            self.assertEqual(len(commands.get("snapshot", [])), 11 if count == 8 else 0)
            trees = pool["inputs"] if count == 8 else [pool["submitted"]]
            for label, repeats, size in [("gate", 2, gate), ("tests", 3, len(control["public"]))]:
                checks = replay[label]
                self.assertEqual(checks[0]["tree"], pool["base"])
                self.assertCountEqual([r["tree"] for r in checks[1:-repeats]], trees)
                self.assertTrue(all(r["count"] == size for r in checks))
                self.assertTrue(all(r["passed"] < size for r in checks[:-repeats]))
                for row in checks[-repeats:]:
                    self.assertEqual(row["tree"], replay["answer"])
                    self.assertEqual(row["passed"], size)
            if count == 8:
                repaired = read("conditions-repaired")["runs"]["revised"]
                self.assertEqual(replay["archive_count"], 12)
                self.assertEqual(replay["answer"], repaired["tree"])
                self.assertEqual(replay["patch"], repaired["identity"]["delta"])
                self.assertEqual(replay["decision"]["arm"], "simplify")
                self.assertEqual(replay["decision"]["voters"], replay["support"]["support"])
                self.assertEqual(len(set(replay["decision"]["voters"])), 8)
                self.assertFalse(replay["cross_run_required"])
                self.assertEqual(replay["donors"], {})
            else:
                self.assertEqual(replay["patch"], read("query-retest")["patch"])
                self.assertEqual(replay["decision"]["arm"], "assignment")

    def test_analogy_decisions_are_separate_from_primary(self):
        trials = rows(RESULTS / "analogy.jsonl")
        self.assertEqual(len(trials), 12)
        successes = Counter()
        for v in trials:
            if v["status"] == "unscored":
                self.assertEqual(self.data[v["case"]]["status"], "unscored")
                continue
            plan = v["plan"]
            source = self.data[plan["case"]]["result"]
            self.assertEqual(plan["trial"], digest(source))
            self.assertEqual(v["recovery_model_calls"], 0)
            for name, method in v["methods"].items():
                trace = method["trace"]
                self.assertEqual(trace, [i["tree"] for i in plan["options"][name]][: len(trace)])
                self.assertLessEqual(len(trace), 4)
                self.assertTrue(set(trace).isdisjoint([source["base"], *source["inputs"]]))
                decisions = [v["evidence"]["probe-" + t]["passed"] for t in trace]
                green = [
                    k for k, row in zip(trace, decisions, strict=True) if row and all(row.values())
                ]
                self.assertEqual(green, [method["answer"]["tree"]] if method["answer"] else [])
                if method["novel"]:
                    answer = method["answer"]["tree"]
                    self.assertTrue(source["pool"]["adaptive"]["all_failed"])
                    self.assertTrue(
                        all(
                            all(v["evidence"][stage + "-" + answer]["passed"].values())
                            for stage in ("gate", "repeat")
                        )
                    )
                    self.assertEqual(read("query-cli")["answer"], answer)
                    self.assertEqual(read("query-projection")["selection"], method["answer"])
                    successes[name, plan["case"]] += 1
        self.assertEqual(successes, {("profiled", "13406"): 1})

    def test_profile_savings_match_actual_processes(self):
        live = read("lazy-live")
        trials = live["trials"]
        self.assertEqual(
            [t["policy"] for t in trials], ["eager", "on-demand", "on-demand", "eager"]
        )
        self.assertEqual([len(t["calls"]) for t in trials], [35, 28, 28, 35])
        self.assertEqual(len({t["trace"] for t in trials}), 1)
        for t in trials:
            self.assertEqual(t["outcome"], trials[0]["outcome"])
            self.assertIsNone(t["outcome"]["winner"])
            self.assertEqual(t["pin"], digest([live["pin"], t["policy"]]))
            self.assertAlmostEqual(t["child_cpu"], sum(c["cpu"] for c in t["calls"]))
            self.assertLessEqual(t["invocation_seconds"], t["search_wall"])
        report = read("lazy-partial")
        self.assertEqual(len(report["rows"]), 12)
        for row in report["rows"]:
            if row["status"] == "compared":
                result = self.data[row["case"]]["result"]
                self.assertEqual(row["trial"], digest(result))
                self.assertLessEqual(set(row["full"]["versions"]), set(row["eager"]["versions"]))
        for stage, expected in [("eager", 12), ("first", 7), ("full", 7)]:
            self.assertEqual(
                sum(len(v[stage]["versions"]) for v in report["rows"] if stage in v), expected
            )

    def test_recovery_after_cheaper_miss_reproduces_identical_patch(self):
        data = read("retention")
        prior = read("query-cli")
        self.assertEqual(data["base"], prior["base_commit"])
        self.assertEqual(data["checks"], 3)
        self.assertNotEqual(data["versions"]["current"], data["versions"]["original"])
        self.assertEqual(data["retained"]["carried_from"], data["first"]["report"])
        self.assertEqual(data["retained"]["trace"][-1], ["retained", prior["answer"], 7, True])
        self.assertEqual(data["retained"]["attempts"], 0)
        self.assertEqual(data["first_hit"]["attempts"], 0)
        self.assertEqual(data["replan"]["attempts"], 1)
        for name, calls in {
            "first": 6,
            "miss": 4,
            "older": 3,
            "retained": 3,
            "replan": 4,
            "first_hit": 3,
        }.items():
            trial = data[name]
            success = name not in ("miss", "older")
            self.assertEqual(trial["status"], "recovered" if success else "budget")
            self.assertEqual(
                trial["tree"], prior["answer"] if success else prior["gate"][1]["tree"]
            )
            self.assertEqual(trial["patch"] == prior["patch"], success)
            self.assertEqual(trial["confirmations"], [7, 7] if success else [5, 5])
            self.assertEqual(trial["cost"]["test_processes"], calls)
            self.assertEqual(trial["cost"]["recovery_model_calls"], 0)
            self.assertIsNone(trial["cost"]["total_agent_usd"])
            self.assertGreaterEqual(trial["wall"], trial["cost"]["test_wall_seconds"])
