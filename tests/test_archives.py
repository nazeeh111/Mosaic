import json
import unittest
from pathlib import Path

RESULTS = Path(__file__).resolve().parents[1] / "bench" / "results"


def read(name):
    return json.loads((RESULTS / f"{name}.json").read_bytes())


class ArchiveChecks(unittest.TestCase):
    def test_cross_language_receipts(self):
        screen = read("multilingual")
        self.assertEqual(len(screen["cases"]), 56)
        self.assertEqual(sum(len(r.get("states", ())) > 1 for r in screen["cases"].values()), 10)
        self.assertEqual(
            sum(
                len(set(r["states"]) - {r["terminal"]})
                for r in screen["cases"].values()
                if "states" in r
            ),
            17,
        )
        cases = read("cross-language")
        self.assertEqual(len({r["case"] for r in cases}), 4)
        for r in cases:
            episode = screen["cases"][r["case"]]
            self.assertEqual(set(episode["states"]), set(r["states"]))
            self.assertEqual(episode["calls"], r["calls"])
            self.assertEqual(episode["reported_usd"], r["reported_usd"])
            self.assertEqual(r["recovery_model_calls"], 0)
            if r["status"] != "scored":
                self.assertEqual(r["case"], "jekyll__jekyll-9141")
                self.assertEqual(r["status"], "reference_outside_fixture")
                continue
            universe = r["universe"]
            self.assertEqual(len(universe), len(r["states"]) + episode["extra_trees"] + 1)
            self.assertFalse(universe[r["base"]]["gate"])
            for name, m in r["methods"].items():
                initial = {r["base"], r["terminal"]}
                if name != "terminal":
                    initial.update(r["states"])
                self.assertTrue(initial <= set(m["trace"]) <= universe.keys())
                self.assertEqual(len(m["trace"]), m["probe"]["queries"])
                self.assertEqual(len(set(m["trace"]) - initial), m["attempts"])
                self.assertLessEqual(m["attempts"], 12)
                key = m["answer"]
                if key:
                    self.assertIn(key, m["trace"])
                    self.assertEqual(universe[key]["public"], r["target"])
                self.assertEqual(m["accepted"], bool(key and universe[key]["gate"]))
                self.assertEqual(m["accepted"], m["confirmation_s"] > 0)

    def test_junit_agrees_on_same_artifact(self):
        reference = read("junit")
        results = reference["versions"]
        (case,) = [r for r in read("cross-language") if r["case"] == reference["instance"]]
        self.assertEqual(case["terminal"], results["terminal"]["tree"])
        self.assertEqual(case["base"], results["base"]["tree"])
        self.assertEqual(case["reference"], results["upstream"]["tree"])
        for row in results.values():
            self.assertEqual(row["tests"], 26)
        for key in ("earlier", "earlier_repeat"):
            self.assertEqual(results[key]["tree"], case["methods"]["adaptive"]["answer"])
            self.assertEqual(results[key]["failed"], [])
        self.assertEqual(results["upstream"]["failed"], [])
        for key in ("base", "terminal"):
            self.assertEqual(results[key]["failed"], ["testEqualsIntegerAndBigInteger"])

    def test_ruby_conflict_and_minimum_on_uncached_table(self):
        receipt = read("ruby-loop")
        table, partial = receipt["complete_table"], receipt["observations"]
        self.assertEqual(len(table), receipt["universe"])
        self.assertEqual(receipt["status"], "exhausted")
        self.assertEqual(table.keys(), partial.keys())
        self.assertEqual(sum(map(len, partial.values())), 285)
        self.assertEqual(sum(map(len, table.values())), 288)
        masks = {mask: tree for mask, tree, role in receipt["trace"]}
        self.assertEqual(set(masks.values()), set(table))
        result = receipt["residual"]
        checks = table[receipt["answer"]]
        self.assertEqual(receipt["answer"], masks[result["witness"]])
        self.assertEqual(sorted(result["missing"]), sorted(k for k, v in checks.items() if not v))
        self.assertEqual(sum(checks.values()), max(sum(v.values()) for v in table.values()))
        self.assertEqual(len(result["missing"]), 1)
        core = result["incompatible"]
        self.assertEqual(len(core), 2)
        for name in checks:
            self.assertTrue(any(row[name] for row in table.values()))
        for key, row in table.items():
            self.assertEqual(row.keys(), checks.keys())
            self.assertTrue(partial[key].items() <= row.items())
            self.assertFalse(all(row[n] for n in core))
        for name in core:
            witness = table[masks[result["drop_witnesses"][name]]]
            self.assertFalse(witness[name])
            self.assertTrue(all(witness[n] for n in core if n != name))

    def test_static_composition_counts_and_comparisons(self):
        def lines(name):
            return list(map(json.loads, (RESULTS / (name + ".jsonl")).read_bytes().splitlines()))

        totals = {"git": 0, "recurring": 0, "passes": 0, "uncertain": 0}
        comparisons = read("merge-comparison")
        issues = set()
        for row, data in zip(lines("production"), lines("bounds"), strict=True):
            self.assertEqual(row["instance"], data["instance"])
            issues.add(row["instance"])
            inputs = {v["tree"] for v in row["pool"].values() if "tree" in v}
            self.assertEqual(data["distinct"], len(inputs))
            self.assertFalse(data["base"]["passed"])
            self.assertTrue(data["positive"]["passed"])
            self.assertEqual(
                data["all_inputs_failed"], all(not row["gates"][k]["passed"] for k in inputs)
            )
            plans = data["methods"]
            git = plans["git"]
            self.assertEqual(
                git.get("clean", 0) + git.get("conflicting", 0), len(inputs) * (len(inputs) - 1)
            )
            union = set(plans["tokens"]["proposals"]) | set(plans["lines"]["proposals"])
            candidates = set(git["proposals"])
            self.assertEqual(set(data["extra"]), union | candidates)
            self.assertFalse((inputs | {row["base"]}) & (union | candidates))
            accepted = set()
            uncertain = set()
            for key, record in data["extra"].items():
                if record["passed"] or "interruption" in data:
                    self.assertIn("repeat", record)
                if record["passed"] != record.get("repeat", record)["passed"]:
                    uncertain.add(key)
                elif record["passed"]:
                    accepted.add(key)
            self.assertFalse(accepted & union)
            self.assertEqual(uncertain, set(data["disagreements"]))
            if "interruption" in data:
                self.assertEqual(uncertain, {data["interruption"]["failed_confirmation"]})
            totals["git"] += len(candidates)
            totals["recurring"] += len(union)
            totals["passes"] += len(accepted)
            totals["uncertain"] += len(uncertain)
            if row["instance"] == comparisons["instance"]:
                self.assertEqual(accepted, set(comparisons["results"]))
                self.assertEqual(len(accepted), 12)
            elif data["all_inputs_failed"]:
                self.assertFalse(accepted)
        self.assertEqual(len(issues), 10)
        self.assertEqual(totals, {"git": 108, "recurring": 22, "passes": 20, "uncertain": 1})
        self.assertEqual(comparisons["observations"], 266)
        counts = [sum(r["mismatches"].values()) for r in comparisons["results"].values()]
        self.assertEqual(sorted(counts), [0] * 8 + [31] * 4)
        for row in comparisons["results"].values():
            self.assertEqual(row["digest"] == comparisons["reference"], not row["mismatches"])

    def test_expansion_decisions_and_charges(self):
        controls = read("expansion-controls")
        rows = list(map(json.loads, (RESULTS / "expansion.jsonl").read_bytes().splitlines()))
        self.assertEqual(len(rows), 8)
        self.assertEqual({r["case"] for r in rows}, controls.keys())
        self.assertEqual(sum(len(r["pool"]) for r in rows), 240)
        valid = [{k: m["tree"] for k, m in r["pool"].items() if "tree" in m} for r in rows]
        self.assertEqual(sum(map(len, valid)), 104)
        self.assertEqual(sum(len(set(v.values())) for v in valid), 78)
        self.assertFalse(controls["13091"]["control"]["eligible"])
        self.assertEqual(len(controls["20438"]["interrupted"]["verified_files"]), 21)
        hits = set()
        for row, pool in zip(rows, valid, strict=True):
            if row["case"] in ("13091", "16429"):
                self.assertEqual(row["status"], "no_inputs" if not pool else "calibration_failed")
                continue
            self.assertEqual(row["status"], "scored")
            self.assertTrue(controls[row["case"]]["control"]["eligible"])
            for arm, n in (("early", 1), ("expanded", 9)):
                outcome = row[arm]
                self.assertEqual(len(outcome["methods"]), n)
                self.assertTrue(outcome["all_inputs_failed"])
                tests = outcome["gates"]
                inputs = {v for k, v in pool.items() if arm == "expanded" or k.startswith("2024")}
                initial = inputs | {outcome["base"]}
                self.assertTrue(all(not tests[k]["passed"] for k in initial))
                if arm == "expanded" and row["case"] == "20438":
                    prior = controls["20438"]["interrupted"]
                    self.assertIn(prior["last_ungraded"], tests)
                    self.assertEqual(len(prior["original_gates"]), 9)
                    for k, v in prior["original_gates"].items():
                        for stat in [
                            "patch",
                            "passed",
                            "executed",
                            "skipped",
                            "failures",
                            "errors",
                        ]:
                            self.assertEqual(v[stat], tests[k][stat])
                probes = outcome["probes"]
                for name, m in outcome["methods"].items():
                    observed = [probes[t] for t in m["trace"]]
                    ids = {o["tree"] for o in observed}
                    self.assertTrue(initial <= ids)
                    self.assertEqual(len(ids), m["probe_calls"])
                    self.assertEqual(len(ids) - len(initial), m["attempts"])
                    self.assertLessEqual(m["attempts"], 12)
                    answer = probes[m["answer"]]["tree"] if m["answer"] is not None else None
                    if answer:
                        self.assertIn(answer, ids)
                    grades = [tests[k] for k in initial | ({answer} if answer else set())]
                    ok = bool(answer and tests[answer]["passed"])
                    self.assertEqual(ok, m["accepted"])
                    self.assertEqual(ok, m["novel"])
                    if ok:
                        self.assertNotIn(answer, initial)
                        self.assertTrue(tests[answer]["repeat"]["passed"])
                        grades.append(tests[answer]["repeat"])
                        hits.add((row["case"], arm, name))
                    self.assertEqual(len(grades), m["gate_calls"])
                    self.assertAlmostEqual(
                        sum(v["seconds"] for v in observed) + m["planner_s"], m["search_s"]
                    )
                    self.assertAlmostEqual(sum(v["seconds"] for v in grades), m["audit_s"])
                    self.assertAlmostEqual(
                        sum(v["cpu"] for v in grades + observed), m["child_cpu_s"]
                    )
        self.assertEqual(
            hits,
            {
                ("12262", "expanded", "additive"),
                ("12262", "expanded", "consensus"),
                ("15809", "expanded", "evolve"),
            },
        )

    def test_order_dependence_and_archived_regressions(self):
        trials = read("order-check")
        self.assertEqual(len(trials), 16)
        for seed in range(8):
            a = trials[f"upstream-{seed}"]
            b = trials[f"merge-{seed}"]
            self.assertTrue(a["passed"])
            self.assertEqual(a["order"], b["order"])
            self.assertEqual(b["passed"], b["order"] == ["x", "y"])
            self.assertEqual(b["passed"], b["printed"] == a["printed"])
        self.assertEqual(sum(m["passed"] for m in trials.values()), 11)
        result = read("regression-states")
        self.assertEqual(len(result["verified"]), 82)
        self.assertEqual(len(result["multilingual"]), 63)
        for name, count in (("verified", 4), ("multilingual", 5)):
            self.assertEqual(sum(r["status"] == "regression" for r in result[name].values()), count)
            for row in result[name].values():
                if row["status"] in {"unapplied", "no_report"}:
                    continue
                target = row["FAIL_TO_PASS"]
                preserved = row["PASS_TO_PASS"]
                self.assertGreater(target["success"] + target["failure"], 0)
                self.assertEqual(
                    row["status"] == "regression",
                    not target["failure"] and preserved["failure"] > 0,
                )
                self.assertEqual(
                    row["status"] == "both", target["failure"] > 0 and preserved["failure"] > 0
                )

    def test_expansion_edits_and_seed_pairs(self):
        follow = read("expanded-challenge")
        original = {
            r["case"]: r
            for r in map(json.loads, (RESULTS / "expansion.jsonl").read_bytes().splitlines())
        }
        for c, study in follow.items():
            run = original[c]["expanded"]
            key = study["ids"]["recovered"]
            self.assertEqual(study["cases"]["recovered"]["patch"], run["gates"][key]["patch"])
            self.assertTrue(study["cases"]["recovered"]["upstream"]["passed"])
        self.assertEqual(sum(follow["12262"]["groups"].values()), 2496)
        django = follow["12262"]["cases"]
        self.assertEqual(django["recovered"]["mismatches"], {})
        self.assertEqual(django["rejected"]["mismatches"], {})
        self.assertFalse(django["rejected"]["upstream"]["passed"])
        sympy = follow["15809"]["cases"]
        self.assertEqual(sympy["recovered"]["mismatches"], {"pair": 6})
        for variant in ("documentation", "restore_host", "restore_donor", "base"):
            self.assertFalse(sympy[variant]["upstream"]["passed"])
        self.assertTrue(sympy["exchange_only"]["upstream"]["passed"])
        self.assertEqual(len(sympy["exchange_only"]["edits"]), 1)
        compared = read("seed-check")
        self.assertEqual(len(compared), 12)
        for r in compared:
            self.assertEqual(r["matched"], {})
            self.assertEqual(r["count"], 996)
            self.assertEqual(r["fixture"], follow["15809"]["fixture"])
            if r["name"] == "recovered":
                self.assertEqual(r["tree"], follow["15809"]["ids"]["recovered"])
        self.assertGreater(len({r["observations"] for r in compared}), 1)
        for seed in range(6):
            self.assertEqual(len({r["observations"] for r in compared if r["seed"] == seed}), 1)

    def test_php_frozen_decisions(self):
        population = read("multilingual")["cases"]
        setup = read("php-setup")
        studies = read("php")
        self.assertEqual({s["case"] for s in studies}, setup.keys())
        for case in studies:
            name = case["case"]
            self.assertEqual(set(case["states"]), set(population[name]["states"]))
            self.assertEqual(case["reported_usd"], population[name]["reported_usd"])
            self.assertEqual(case["recovery_model_calls"], 0)
            if case["status"] == "uncalibrated":
                self.assertTrue(name.endswith("-7663"))
                self.assertEqual(case["control"], [24, 30, False, True])
                self.assertNotIn("methods", case)
                continue
            self.assertEqual(case["status"], "scored")
            self.assertEqual(case["control"][1:], [31, False, True])
            self.assertEqual(
                len(case["universe"]), 1 + len(case["states"]) + population[name]["extra_trees"]
            )
            self.assertEqual(len(case["methods"]), 9)
            self.assertEqual(case["unknown"], [])
            for method, result in case["methods"].items():
                self.assertEqual(result["attempts"], 0)
                self.assertIn(result["answer"], case["states"])
                self.assertEqual(result["accepted"], case["universe"][result["answer"]]["gate"])
                self.assertEqual(result["accepted"], name.endswith("-3005"))
                if name.endswith("-3005"):
                    before = setup[name]["post_loader_run"]
                    self.assertEqual(before["decisions"][method]["trace"], result["trace"])
                    self.assertIn(result["answer"], before["confirmations"])
            self.assertEqual(
                sum(r["public"] == 31 and r["gate"] is True for r in case["universe"].values()),
                12 if name.endswith("-3005") else 0,
            )

    def test_partition_separates_upstream_passes_from_additional_failures(self):
        rows = list(map(json.loads, (RESULTS / "partition.jsonl").read_bytes().splitlines()))
        self.assertEqual({r["case"] for r in rows}, {"11885", "14170", "16560", "16950"})
        self.assertEqual(sum(r["calls"] for r in rows), 218)
        extra = read("partition-challenge")
        self.assertEqual(set(extra), {"16560", "16950"})
        for row in rows:
            self.assertIsNone(row["price_usd"])
            self.assertEqual(row["recovery_model_calls"], 0)
            if row["case"] == "14170":
                self.assertEqual(row["status"], "control_mismatch")
                self.assertEqual(len(row["controls"]), 4)
                self.assertNotIn("methods", row)
                continue
            records = row["evidence"]
            for who in ("base", "submitted"):
                self.assertFalse(all(records["gate-" + row[who]]["passed"].values()))
            for name, m in row["methods"].items():
                answer = m["answer"]
                self.assertLessEqual(len(m["trace"]), 12)
                self.assertEqual(m["public_cost"]["calls"], 2 + len(m["trace"]))
                self.assertEqual(m["profile_cost"]["calls"], 2 if name == "partition" else 0)
                self.assertEqual(answer is not None, name == "partition")
                self.assertEqual(m["accepted"], name == "partition" and row["case"] in extra)
                if answer:
                    self.assertNotIn(answer, [row["base"], row["submitted"]])
                    self.assertTrue(all(records["probe-" + answer]["passed"].values()))
                    self.assertEqual(
                        all(records["gate-" + answer]["passed"].values()), m["accepted"]
                    )
                if m["accepted"]:
                    self.assertTrue(all(records["repeat-" + answer]["passed"].values()))
                    grid = extra[row["case"]]
                    recovered = grid["rows"]["recovered"]
                    self.assertEqual(recovered["identity"]["tree"], answer)
                    self.assertNotEqual(recovered["observations"], grid["reference"])
                    self.assertEqual(
                        grid["rows"]["repeat"]["observations"], recovered["observations"]
                    )
                    self.assertEqual(
                        (sum(recovered["mismatches"].values()), grid["count"]),
                        (36, 600) if row["case"] == "16560" else (24, 180),
                    )

    def test_real_commit_coverage_and_retest(self):
        result = read("live-repair")
        self.assertTrue(result["audited"] and result["novel"])
        self.assertEqual(result["decision"]["arm"], "transfer")
        self.assertEqual(result["cost"]["test_processes"], 7)
        self.assertEqual(result["cost"]["profiles"], 2)
        self.assertEqual(result["cost"]["profile_errors"], 0)
        self.assertEqual(result["cost"]["recovery_model_calls"], 0)
        self.assertEqual(result["attempt"]["distinct"], 1)
        self.assertIsNone(result["attempt"]["usd"])
        self.assertEqual([v["passed"] for v in result["tests"]], [1, 8, 9, 9, 9])
        self.assertEqual([v["passed"] for v in result["gate"]], [66, 74, 75, 75])
        self.assertEqual(len({v["tree"] for v in result["gate"]}), 3)
        receipt = read("input-retests")
        self.assertEqual(result["answer"], receipt["answer"])
        self.assertEqual(len(receipt["retests"]), 7)
        for key, rows in receipt["retests"].items():
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0]["verdict"], rows[1]["verdict"])
            self.assertEqual(rows[0]["patch"], rows[1]["patch"])
            if key == receipt["answer"]:
                self.assertEqual(rows[0]["executed"], 74)
                self.assertEqual(rows[0]["patch"], result["patch"])
                self.assertEqual(rows[0]["verdict"], "passed")
            else:
                self.assertNotEqual(rows[0]["verdict"], "passed")

    def test_php_providers_and_independent_lint(self):
        import hashlib

        rows = list(map(json.loads, (RESULTS / "php-vectors.jsonl").read_bytes().splitlines()))
        self.assertEqual(len(rows), 3)
        originals = {r["case"]: r for r in read("php")}
        for r in rows:
            self.assertTrue(r["calibrated"])
            self.assertEqual(set(r["inputs"]), set(originals[r["case"]]["states"]))
            self.assertFalse(r["controls"][0]["target"])
            self.assertTrue(r["controls"][1]["target"])
            self.assertTrue(set(r["inputs"]).isdisjoint(r["extra"]))
            count = int(r["case"].split("-")[-1])
            self.assertEqual(len(r["extra"]), {3005: 12, 7663: 571, 7875: 3}[count])
            accepted = [m for m in r["extra"].values() if m.get("target") and not m["failed"]]
            if count == 3005:
                self.assertEqual(len(accepted), 9)
                self.assertTrue(all(m["repeat"]["target"] for m in accepted))
                self.assertTrue(all(m["target"] for m in r["inputs"].values()))
            else:
                self.assertFalse(accepted)
                self.assertEqual(
                    len(r["inputs"][r["terminal"]]["failed"]), 3 if count == 7663 else 14
                )
            if count == 7663:
                unknown = {k for k, v in r["extra"].items() if v["status"] == "unknown"}
                lint = read("php-lint")
                data = json.dumps(
                    r, sort_keys=True, ensure_ascii=False, separators=(",", ":")
                ).encode()
                self.assertEqual(lint["history"], hashlib.sha256(data).hexdigest())
                self.assertEqual(len(unknown), 128)
                self.assertEqual(len(lint["runs"]), 2)
                for run in lint["runs"]:
                    self.assertEqual(unknown, {k for k, v in run["passed"].items() if not v})
                    self.assertTrue(run["passed"]["base"] and run["passed"]["reference"])

    def test_pytest_workflow(self):
        record = read("pytest-workflow")
        self.assertEqual(record["files"]["boltons/iterutils.py"], record["reconstructed"])
        self.assertEqual(record["checks"], 58)
        self.assertEqual(record["cost"]["test_processes"], 8)
        self.assertEqual(record["cost"]["profiles"], 2)
        self.assertEqual(record["cost"]["recovery_model_calls"], 0)
        self.assertEqual(record["choice"]["arm"], "transfer")
        rows = record["observations"]
        self.assertEqual([len(r["failed"]) for r in rows], [2, 1, 1, 0, 0, 0])
        self.assertEqual(set(rows[0]["failed"]), set(rows[1]["failed"] + rows[2]["failed"]))
        self.assertEqual(len({r["tree"] for r in rows[:4]}), 4)
        self.assertEqual(len({r["tree"] for r in rows[3:]}), 1)

    def test_coverage_expansion_is_recomputed_from_observations(self):
        from bench.verify_transfer import verify

        costs = verify(RESULTS / "exposure.jsonl")
        self.assertEqual(len(costs), 7)
        self.assertEqual(costs["one/transfer"]["novel"], 1)
        self.assertEqual(costs["pool/transfer"]["accepted"], 1)
        self.assertEqual(costs["pool/transfer"]["profiling"], 46)
        self.assertEqual(costs["pool/transfer"]["extra"], 5)
        self.assertEqual(sum(v["novel"] for v in costs.values()), 1)
        self.assertEqual(sum(v["answers"] for v in costs.values()), 2)

    def test_profile_replay_charges_only_used_versions(self):
        historical = {
            row["case"]: row
            for row in map(json.loads, (RESULTS / "exposure.jsonl").read_bytes().splitlines())
        }
        replay = read("lazy")
        self.assertEqual({x["case"] for x in replay["rows"]}, set(historical))
        counts = []
        for item in replay["rows"]:
            trial = historical[item["case"]]
            self.assertEqual(item["original"], len(trial["pool"]["transfer"]["profiled"]))
            counts.append(
                [len(item[name]["versions"]) for name in ("eager", "first", "stop", "full")]
            )
            available = set(item["eager"]["versions"])
            for name in ("eager", "full", "stop", "first"):
                selection = item[name]["versions"]
                self.assertEqual(len(selection), len(set(selection)))
                self.assertTrue(set(selection) <= available)
                available = set(selection)
                for field in ("cpu", "seconds"):
                    self.assertAlmostEqual(
                        item[name][field],
                        sum(trial["evidence"]["profile-" + k][field] for k in selection),
                    )
        self.assertEqual([sum(c) for c in zip(*counts)], [36, 28, 28, 29])
