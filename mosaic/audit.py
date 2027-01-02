"""Offline consistency checks. No candidate code or model calls."""

from __future__ import annotations

import json
import math
from pathlib import Path

from . import experience
from .diagnosis import after_handoff, contributors, labels, refine
from .edits import bits
from .engine import checked_profile, handoff, profile_identity, recall, recheck, solve
from .factors import certificate, consistent
from .feedback import accounting
from .fragments import assemble
from .workspace import canonical, digest


def _require(condition, what):
    if not condition:
        raise ValueError(f"evidence mismatch: {what}")


def _same(left, right):
    """Match persisted JSON, where true, 1 and 1.0 have distinct encodings."""
    return canonical(left) == canonical(right)


def _read(path):
    def unique(pairs):
        obj = dict(pairs)
        _require(len(obj) == len(pairs), "duplicate key")
        return obj

    return json.loads(Path(path).read_bytes(), object_pairs_hook=unique)


def _check_space(report, space, spec):
    """Rebuild metadata even if the replay never exercises the conflicting edit."""
    expected = {
        "edits": {str(b): vars(e) for b, e in space.items.items()},
        "conflicts": {str(b): c for b, c in space.conflicts.items() if c},
        "hints": {str(b): c for b, c in space.hints.items()},
        "wrappers": {str(b): c for b, c in space.wrappers.items()},
        "inversions": {str(b): pair for b, pair in space.recipes.items()},
        "exchanges": {str(b): pair for b, pair in space.swaps.items()},
        "requires": spec.get("requires", {}),
    }
    for field, value in expected.items():
        _require(_same(report.get(field), value), "coordinates" if field == "edits" else field)


def _legacy_residual(report, space):
    """Check a timed diagnosis from before the clock boundary was logged."""
    task = report["residual"]
    evidence = {r["tree"]: r for r in report["trace"]}
    masks = {r["mask"] for r in report["trace"] if space.valid(r["mask"])}
    # Equal source bytes may have several valid derivations. Only the
    # first measurement appears in the trace.
    claimed = {task["witness"], *task["drop_witnesses"].values()}
    _require(all(space.valid(m) for m in claimed), "inadmissible witness")
    masks.update(claimed)
    if report["exhaustive"]:
        whole, complete = space.universe()
        _require(complete, "incomplete enumeration")
        masks.update(whole)
        claimed.update(whole)
    rows = {}
    unknown = {}
    for mask in sorted(masks):
        row = evidence.get(digest(space.render(mask)))
        if row is None or row["passed"] is None:
            _require(mask not in claimed, "missing proof row")
            continue
        if skipped := row.get("unknown", 0):
            unknown[mask] = skipped
        rows[mask] = row["passed"] | skipped
    paired = report.get("diagnosis", "v1") != "v1"
    expected, _ = refine(
        rows, unknown, report["names"], report["exhaustive"], compact=paired, match=paired
    )
    # Ties among deletion witnesses depend on encounter order. Check the
    # recorded witnesses directly against measured (never optimistic) bits.
    _require(expected is not None, "unresolved diagnosis")
    drops = task["drop_witnesses"]
    _require(set(drops) == set(expected["incompatible"]), "missing drop witness")
    for name, mask in drops.items():
        passed = rows[mask] & ~unknown.get(mask, 0)
        _require(
            set(expected["incompatible"]) - {name} <= set(labels(passed, report["names"])),
            "drop witness",
        )
    _require({**expected, "drop_witnesses": drops} == task, "residual")


def audit(ledger, path):
    """Check the ledger, derivation, replay decisions and exported bytes.

    This detects drift or accidental corruption. Trust in the machine that
    produced a local ledger is a separate question.
    """
    return validated(ledger, path)[0]


def validated(ledger, path):
    """Return the exact report, edit space and card that passed the audit."""
    ws = ledger.ws
    folder = Path(path).parent
    report = _read(path)
    _require(folder.name == digest(report)[:20], "report ID")
    _require(_same(report.get("version"), 1), "report version")
    for name in ("budget", "seed"):
        _require(type(report[name]) is int, name)
    _require(type(report["reduce"]) is bool, "reduce")
    _require(
        (ws.key, ws.revision, ws.names) == (report["task"], report["base"], report["names"]), "task"
    )
    _require(
        report.get("diagnosis", "v1") in ("v1", "bounds-v2", "selective-v3"), "diagnosis version"
    )
    handoff_version = report.get("handoff_version", 1)
    _require(type(handoff_version) is int and handoff_version in (1, 2, 3), "handoff version")
    origins = ledger.snapshots()[: len(report["snapshots"])]
    _require(
        _same(
            origins,
            [{k: v for k, v in snap.items() if k != "mask"} for snap in report["snapshots"]],
        ),
        "origin",
    )
    simplify = report.get("profile_plan") == "on-demand-v3"
    extended = simplify or report.get("profile_plan") == "on-demand-v2"
    composition_version = report.get("composition_version")
    if "compositions" in report or "composition_version" in report:
        _require(
            type(composition_version) is int and composition_version in (1, 2, 3, 4, 5),
            "composition origins",
        )
    space, masks, pool = assemble(
        ledger,
        report["snapshots"],
        assignments=extended,
        simplify=simplify,
        propagate="propagated" in report,
        compose="compositions" in report,
        composition_version=composition_version,
        scoped=report.get("propagation_version") in (3, 4, 5, 6, 7),
        project=report.get("propagation_version") in (4, 5, 6, 7),
        align=report.get("propagation_version") in (5, 6, 7),
        hooks=report.get("propagation_version") in (6, 7),
        repeat_calls=report.get("propagation_version") == 7,
    )
    if "compositions" in report or "composition_version" in report:
        _require(
            _same(
                report.get("compositions"), {str(b): site for b, site in space.compositions.items()}
            ),
            "composition origins",
        )
    if "propagated" in report or "propagation_version" in report:
        version = report.get("propagation_version", 1)
        _require(type(version) is int and version in (1, 2, 3, 4, 5, 6, 7), "propagation version")
        _require(
            _same(report.get("propagated"), {str(b): site for b, site in space.propagated.items()}),
            "propagation origins",
        )
    if simplify:
        _require(
            _same(report.get("branches"), {str(bit): site for bit, site in space.branches.items()}),
            "branch support",
        )
    if extended:
        _require(
            "profiles" in report
            and _same(
                report["assignments"], {str(bit): data for bit, data in space.assignments.items()}
            ),
            "assignment origins",
        )
    _require(all(_same(masks[s["tree"]], s["mask"]) for s in report["snapshots"]), "donor masks")
    preserve = report["method"] == "preserve"
    if preserve:
        _require(
            report.get("seconds") is None
            and "profiles" not in report
            and "carried_from" not in report,
            "preservation mode",
        )
    else:
        _check_space(report, space, ws.spec)
    _require(_same(report.get("isolate"), ws.spec.get("isolate")), "isolated checks")
    fresh = {}

    def charge(event, raw):
        seq = event["evidence"]
        _require(type(seq) is int and type(event["cached"]) is bool, "measurement identity")
        if not event["cached"]:
            _require(seq not in fresh, "duplicate measurement")
            fresh[seq] = len(raw["commands"]), raw["elapsed"]

    def evidence(obs, key):
        raw = ledger.evidence(key, report["fingerprint"], obs)
        if raw["passed"] is not None:
            unknown = raw.get("unknown", 0)
            missing = {n for i, n in enumerate(ws.names) if unknown & (1 << i)}
            _require(
                (
                    missing <= set(ws.spec.get("defer", []))
                    or raw.get("inherited", {}).get("unavailable")
                )
                and set(raw["checks"]) == set(ws.names) - missing,
                "check coverage",
            )
            _require(
                not unknown or (not unknown & ~ws.target and False in raw["checks"].values()),
                "partial success",
            )
            passed = sum(1 << i for i, n in enumerate(ws.names) if raw["checks"].get(n))
            _require(passed == raw["passed"], "verdict bits")

        return raw

    answers = {}

    def check(obs, key, *, confirmation=False):
        raw = evidence(obs, key)
        charge(obs, raw)
        if confirmation:
            _require(
                not any(k in raw for k in ("shared", "inherited", "extends"))
                and not raw.get("unknown"),
                "incomplete confirmation",
            )
            if raw["passed"] is not None:
                expected = ([None] if "probe" in ws.spec else []) + sorted(
                    ws.spec.get("checks", {})
                )
                _require([c["check"] for c in raw["commands"]] == expected, "confirmation commands")
        if ws.spec.get("isolate"):
            tree = ledger.tree(key)
            for name, paths in ws.spec["isolate"].items():
                scope = digest({p: tree[p] for p in paths})
                for cmd in raw["commands"]:
                    if cmd["check"] == name:
                        _require(cmd.get("scope") == scope, "wrong command scope")
            if obs.get("passed") is not None:
                _require(
                    consistent(answers, ws.spec["isolate"], tree, raw["checks"]),
                    "unresolved scope disagreement",
                )
        _require(_same(obs["duration"], 0 if obs["cached"] else raw["elapsed"]), "duration")
        _require(_same(raw.get("unknown", 0), obs.get("unknown", 0)), "deferred checks")
        _require(_same(raw.get("distance"), obs.get("distance")), "distance hint")
        _require(_same(raw.get("comparison"), obs.get("comparison")), "comparison hint")
        _require(_same(raw.get("source_errors"), obs.get("source_errors")), "source errors")
        if obs.get("role") == "resolve":
            _require(raw.get("focus") == obs["decision"].get("check"), "resolution scope")
        _require(_same(raw.get("inherited"), obs.get("inherited")), "prior rejection")
        _require(_same(raw.get("shared"), obs.get("shared")), "shared checks")
        if raw.get("shared") and not obs["cached"]:
            _require(obs.get("role") in ("input", "search", "reduce"), "fresh execution required")
            _require(
                all(
                    link["evidence"] in fresh and link["evidence"] < obs["evidence"]
                    for link in raw["shared"].values()
                ),
                "missing command in this search",
            )
        if obs.get("contradiction"):
            conflict = obs["contradiction"]
            if "scope" in conflict:
                name = conflict["scope"]
                paths = ws.spec.get("isolate", {}).get(name)
                _require(paths and raw["passed"] is not None, "scope contradiction")
                tree = ledger.tree(key)
                for event, expected in ((conflict, False), (conflict["against"], True)):
                    peer = evidence(event, event["tree"])
                    other_tree = ledger.tree(event["tree"])
                    _require(
                        peer["passed"] is not None
                        and peer["checks"].get(name) is expected
                        and all(tree[p] == other_tree[p] for p in paths),
                        "scope contradiction",
                    )
            else:
                prior = evidence(conflict, key)
                other = evidence(conflict["against"], key) if "against" in conflict else raw
                _require(
                    None not in (prior["passed"], raw["passed"], other["passed"])
                    and (prior["passed"] ^ other["passed"])
                    & ~(prior.get("unknown", 0) | other.get("unknown", 0)),
                    "contradiction",
                )
            raw = {**raw, "passed": None, "error": "contradictory measurements"}
        _require(all(_same(raw[k], obs[k]) for k in ("passed", "error", "checks")), "verdict")

    trace = report["trace"]
    distance = ws.spec.get("probe", {}).get("distance", False)
    _require(_same(report.get("distance_version"), 1 if distance else None), "distance version")
    input_masks = None
    if "live" in report:
        live = report["live"]
        values = live["inputs"]
        _require(
            report["method"] == "intervene"
            and type(values) is list
            and 1 <= len(values) <= 32
            and len(set(values)) == len(values)
            and set(values) <= pool
            and values[0] == live["tree"],
            "live scope",
        )
        input_masks = {masks[k] for k in values}
        _require(
            all(r["cached"] == (r["tree"] != values[0]) for r in trace if r["role"] == "input"),
            "live measurement",
        )
    if distance:
        count = sum(r["decision"].get("arm") == "distance" and not r["cached"] for r in trace)
        _require(report["cost"]["distance_queries"] == count, "distance queries")
    _require(report["cost"].get("distinct_excerpts", 0) == len(space.excerpts), "excerpt count")
    if space.fragments:
        _require(report["cost"]["distinct_fragments"] == len(space.fragments), "fragment count")
        queries = sum(
            row["decision"].get("arm") == "fragment" and not row["cached"] for row in trace
        )
        _require(report["cost"]["fragment_queries"] == queries, "fragment queries")
    advice = None
    if "experience" in report:
        advice = experience.preferences(space, report["experience"], ws.key)
        _require(report["cost"]["experience_matches"] == len(advice), "experience matches")
        _require(
            report["cost"]["experience_queries"] == experience.queries(trace), "experience queries"
        )
    memory = recall(ledger, report.get("carried_from"), space, report["fingerprint"], origins)
    if "live" in report:
        memory = {m: r for m, r in memory.items() if not r.get("unknown")}
        _require(not any(r.get("unknown") for r in trace), "deferred live verdict")
    for row in trace:
        _require(type(row["mask"]) is int, "trace mask")
        if row["role"] == "retained":
            earlier = memory.get(row["mask"])
            _require(
                earlier and row["cached"] and earlier["evidence"] == row["evidence"],
                "retained observation",
            )
        check(row, row["tree"])
        if not preserve:
            _require(digest(space.render(row["mask"])) == row["tree"], "proposed tree")
    profiles = {}
    if "map_version" in report:
        _require(
            type(report["map_version"]) is int
            and report["map_version"] in (1, 2, 3)
            and "profiles" in report
            and report.get("profile_plan") == "on-demand-v3",
            "trace map version",
        )
    if "profiles" in report:
        _require(
            report.get("profile_plan", "eager")
            in ("eager", "on-demand-v1", "on-demand-v2", "on-demand-v3"),
            "profile plan",
        )
        eligible = {
            r["tree"]: r["passed"]
            for r in trace
            if (
                r["role"] in ("base", "input")
                or ("map_version" in report and r["role"] in ("retained", "search"))
            )
            and r["passed"] is not None
            and not r.get("unknown")
        }
        for key, entry in report["profiles"].items():
            _require(key in eligible, "profile source")
            charge(entry, ledger.evidence(key, profile_identity(report["fingerprint"]), entry))
            profiles[key] = checked_profile(
                ledger, report["fingerprint"], key, eligible[key], entry
            )
            _require((entry["error"] is None) == (profiles[key] is not None), "profile verdict")
    # Replay the decisions at the recorded deadline boundary. This cannot
    # establish wall time independently. Older timed reports omit the poll.
    seconds = report.get("seconds")
    poll = report.get("deadline_poll")
    if seconds is not None:
        _require(math.isfinite(seconds) and seconds > 0, "deadline")
        if poll is not None:
            _require(
                type(poll) is int and poll > 0 and report["elapsed"] >= seconds, "deadline poll"
            )
    else:
        _require(poll is None, "unexpected deadline poll")
    replayed = seconds is None or "deadline_poll" in report
    _require(replayed or "syntax_screen" not in report, "unreplayed syntax decisions")
    if report["status"] == "unstable":
        _require(report["winner"] is None and report["residual"] is None, "unstable result")
    if replayed:
        stream = iter(trace)

        def recorded_measure(tree, role):
            item = next(stream, None)
            _require(item and digest(tree) == item["tree"] and item["role"] == role, "search order")
            return {
                "passed": item["passed"],
                "cached": item["cached"],
                "unknown": item.get("unknown", 0),
                "distance": item.get("distance"),
                "comparison": item.get("comparison"),
                "inherited": item.get("inherited", {}),
            }

        used = set()

        def recorded_coverage(tree, value):
            key = digest(tree)
            _require(key in profiles, "missing profile")
            used.add(key)
            return profiles[key]

        version = report.get("separation_version", 1)
        _require(
            type(version) is int
            and (version == 1 or (version in (2, 3) and report["method"] == "separate")),
            "separation version",
        )
        if "comparison_version" in report:
            _require(
                type(report["comparison_version"]) is int
                and report["comparison_version"] == 2
                and any(t.get("comparison") for t in trace),
                "comparison version",
            )
        if "interaction_version" in report:
            _require(
                type(report["interaction_version"]) is int
                and report["interaction_version"] in (1, 2)
                and report["method"] in ("separate", "intervene", "adaptive"),
                "interaction version",
            )
        if "syntax_screen" in report:
            from .engine import bundled_python

            _require(bundled_python(ws.spec), "syntax screen runner")
        context = None
        if preserve:
            from .preservation import recorded

            context = recorded(ledger, report, charge)
        replay = solve(
            space,
            ws.names,
            recorded_measure,
            context=context,
            preservation_version=report.get("preservation", {}).get("version", 1),
            screen_python="syntax_screen" in report,
            budget=report["budget"],
            method=report["method"],
            separation_version=version,
            comparison_version=report.get("comparison_version", 1),
            interactions="interaction_version" in report,
            compact=report.get("interaction_version") == 2,
            map_tests=report.get("map_version", 0),
            seed=report["seed"],
            policy=report["policy_order"],
            reduce=report["reduce"],
            memory=memory,
            input_masks=input_masks,
            replay_poll=poll,
            distance=distance,
            preferences=advice,
            isolate=ws.spec.get("isolate"),
            partial_propagation=report.get("propagation_version") in (2, 3, 4, 5, 6, 7),
            coverage=recorded_coverage if "profiles" in report else None,
            eager_profiles=report.get("profile_plan", "eager") == "eager",
            paired_bounds=report.get("diagnosis", "v1") != "v1",
            selective=(lambda tree, name: recorded_measure(tree, "resolve"))
            if report.get("diagnosis") == "selective-v3"
            else None,
        )
        _require(
            _same(replay.get("syntax_screen"), report.get("syntax_screen")), "syntax decisions"
        )
        _require(
            _same(replay.get("preservation"), report.get("preservation")), "preservation decisions"
        )
        if preserve:
            _check_space(report, space, ws.spec)
            for row in trace:
                _require(digest(space.render(row["mask"])) == row["tree"], "proposed tree")
        _require(replay.get("deadline_poll") == poll, "unreachable deadline poll")
        _require(used == profiles.keys(), "unused profile")
        _require(next(stream, None) is None, "unused observations")
        for a, b in zip(trace, replay["trace"], strict=True):
            _require(_same((a["mask"], a["decision"]), (b["mask"], b["decision"])), "decision")
        if report["status"] != "unstable":
            for name in (
                "winner",
                "first_winner",
                "first_hit",
                "residual",
                "status",
                "attempts",
                "universe",
                "invalid_observations",
                "exhaustive",
                "single_deletion_minimal",
            ):
                _require(_same(replay.get(name), report.get(name)), name)
    elif report["residual"]:
        _require((report["status"] == "exhausted") == report["exhaustive"], "search scope")
        _legacy_residual(report, space)
    if "scope_certificate" in report:
        proof = certificate(space, ws.names, ws.spec.get("isolate"), trace, report["residual"])
        _require(
            proof
            and replayed
            and report["status"] in ("budget", "no_proposal", "time_limit")
            and _same(proof, report["scope_certificate"]),
            "scope certificate",
        )
    card = None
    diagnostic = report.get("handoff_version") == 3
    if diagnostic:
        _require(report["status"] in ("broken_base", "unstable", "inconclusive"), "recheck status")
        _require(not (folder / "next.json").exists(), "unexpected handoff")
        wanted = recheck(ledger, report)
        if wanted:
            _require(_same(_read(folder / "recheck.json"), wanted), "recheck")
            for row in wanted["programs"]:
                ledger.tree(row["tree"])
        else:
            _require(not (folder / "recheck.json").exists(), "unexpected recheck")
    chosen = report["winner"]
    if chosen is None and report["residual"]:
        chosen = report["residual"]["witness"]
    previous = max((r["evidence"] for r in trace), default=0)
    for row in report["confirmations"]:
        expected = report.get("tree") or row.get("tree")
        _require(expected and any(t["tree"] == expected for t in trace), "confirmation tree")
        _require(row.get("tree", expected) == expected, "target drift")
        check(row, expected, confirmation=True)
        _require(not row["cached"] and row["evidence"] > previous, "confirmation order")
        previous = row["evidence"]
    cost = report["cost"]
    if "worker_test_receipts" in cost:
        receipts = cost["worker_test_receipts"]
        _require(type(receipts) is dict and receipts, "worker receipts")
        recorded = accounting(r for r in ledger.runs() if r["run"] in receipts)
        _require(
            _same({k: v for k, v in cost.items() if k.startswith("worker_test_")}, recorded),
            "worker test costs",
        )
    if report["method"] == "quick" or "live" in report:
        inputs = set(pool) - {digest(ws.base)}
        known = {r["tree"] for r in trace if r["passed"] is not None}
        _require(
            _same(cost.get("history_programs"), len(inputs))
            and _same(cost.get("unmeasured_history"), len(inputs - known)),
            "history accounting",
        )
    if "isolate" in ws.spec:
        shared = sum(len(r.get("shared", {})) for r in trace if not r["cached"])
        _require(_same(cost.get("shared_checks"), shared), "shared check count")
    _require(_same(cost["recovery_model_calls"], 0), "recovery model calls")
    _require(_same(cost["cache_hits"], sum(row["cached"] for row in trace)), "cache hits")
    _require(_same(cost["test_processes"], sum(n for n, _ in fresh.values())), "test processes")
    _require(
        type(cost["test_wall_seconds"]) in (int, float)
        and math.isclose(
            cost["test_wall_seconds"], math.fsum(t for _, t in fresh.values()), rel_tol=1e-12
        ),
        "test time",
    )
    if chosen is not None:
        _require(space.valid(chosen), "inadmissible result")
        tree = space.render(chosen)
        _require(digest(tree) == report["tree"], "selected tree")
        name = "solution.patch" if report["winner"] is not None else "witness.patch"
        payload = (folder / name).read_bytes()
        _require(ws.patch(tree) == payload and digest(payload) == report["patch_sha256"], "patch")
        chosen_row = next((r for r in reversed(trace) if r["tree"] == report["tree"]), None)
        _require(chosen_row and not chosen_row.get("unknown"), "incomplete selected tree")
        verdict = chosen_row["passed"]
        _require(
            verdict is not None
            and report["confirmations"]
            and all(r["passed"] == verdict and not r["cached"] for r in report["confirmations"]),
            "confirmation",
        )
        if report["winner"] is not None:
            _require(verdict == ws.target, "incomplete solution")
            _require(
                report.get("excerpt_match", False) is space.matches_excerpt(tree),
                "excerpt provenance",
            )
            failed = {
                r["tree"]
                for r in trace
                if (r["role"] == "input" or report["method"] == "quick")
                and r["passed"] not in (None, ws.target)
            }
            novel = bool(
                pool
                and report["tree"] not in pool
                and set(pool) - {digest(ws.base)} <= failed
                and not report.get("excerpt_match")
            )
            _require(
                report["new_over_failed_pool"] is novel, "unsuccessful pool or excerpt novelty"
            )
        elif not diagnostic:
            card = _read(folder / "next.json")
            _require(_same(card, handoff(ledger, report, space)), "handoff")
        # Check exact attribution, including the absence of donors for base-only
        # simplifications. Compute necessity independently via the donor sets.
        sources = {
            str(b): sorted({s["run"] for s in report["snapshots"] if s["mask"] & b})
            for b in bits(space.inputs(chosen))
        }
        _require(report.get("donors") == sources, "provenance")
        if report["winner"] is not None:
            common = {s["run"] for s in report["snapshots"]}
            for runs in sources.values():
                common.intersection_update(runs)
            _require(report.get("cross_run_required") is (not common), "cross-run attribution")
    summary = {
        "id": folder.name,
        "status": report["status"],
        "observations": len(trace),
        "decision_replay": replayed,
        "consistent": True,
        "task": ws.key,
    }
    if chosen is not None:
        summary["contributors"] = contributors(sources)
        if "handoff_starts" in report:
            starts = report["handoff_starts"]
            donors = {run for runs in sources.values() for run in runs}
            available = {r["run"]: (r["outcome"] or {}).get("start_tree") for r in ledger.runs()}
            _require(
                isinstance(starts, dict)
                and starts
                and starts.keys() <= donors
                and all(
                    isinstance(oid, str) and oid == available.get(run) and oid != digest(ws.base)
                    for run, oid in starts.items()
                ),
                "handoff origins",
            )
            versions = {r["tree"]: r["mask"] for r in trace}
            versions.update(
                {s["tree"]: s["mask"] for s in report["snapshots"] if "fragment" not in s}
            )
            summary["after_handoff"] = after_handoff(sources, starts, versions)
    return summary, report, space, card
