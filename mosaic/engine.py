"""Search and evidence accounting, independent of how runs were produced."""

from __future__ import annotations

import itertools
import math
import time
import warnings
from dataclasses import asdict

from . import comparisons
from . import experience as lessons
from .analogy import propose as assignment_proposals
from .branches import propose as branch_proposals
from .composition import proposals as composition_proposals
from .diagnosis import contrast, next_check, refine
from .distance import LIMIT
from .distance import propose as distance_proposal
from .edits import Edit, bits
from .execution import evaluate, profile
from .factors import certificate, join
from .feedback import accounting
from .fragments import assemble, overlays
from .influence import on_demand, proposals
from .interactions import Experiment
from .intervention import intervene
from .propagation import proposals as propagation_proposals
from .search import Planner
from .separation import locate, separate
from .workspace import canonical, digest


def remap(space, previous_edits, previous_trace, limit=256):
    """Rebase previous experiments onto a changed collection of donors.

    Bit positions change when even one more donor arrives. Require the
    same edit coordinates, admissible combination and byte identity.
    The caller must still supply the actual, cached observation.
    """
    index = {e: b for b, e in space.items.items()}
    translate = {old: index.get(e) for old, e in previous_edits.items()}
    eligible = []
    for row in previous_trace:
        if row["role"] in {"base", "input", "resolve", "retry"} or row["passed"] is None:
            continue
        mapped = [translate[b] for b in bits(row["mask"])]
        if None in mapped:
            continue
        mask = sum(mapped)
        if space.valid(mask) and digest(space.render(mask)) == row["tree"]:
            eligible.append(mask)
        if len(eligible) >= limit:
            break
    return eligible


def recall(ledger, parent, space, fingerprint, snapshots):
    """Carry measured proposals across a growing pool without changing attribution."""
    if not parent:
        return {}
    prior = ledger.report(parent)
    if prior["fingerprint"] != fingerprint or prior["status"] not in {
        "recovered",
        "budget",
        "exhausted",
        "no_proposal",
        "time_limit",
    }:
        return {}
    origins = [{k: v for k, v in s.items() if k != "mask"} for s in prior["snapshots"]]
    if origins != snapshots[: len(origins)]:
        raise ValueError("prior snapshot history changed")
    items = {int(b): Edit(**e) for b, e in prior["edits"].items()}
    if prior["status"] == "recovered":
        # The previous solution can fall outside a new planner's short list.
        # Reuse a confirmed observation only if its derivation still renders.
        confirmation = prior["confirmations"][-1]
        if confirmation["tree"] != prior["tree"] or confirmation["passed"] != ledger.ws.target:
            raise ValueError("prior confirmation changed")
        row = {**confirmation, "role": "retained", "mask": prior["winner"]}
        return {m: row for m in remap(space, items, [row])}
    # With unchanged inputs, normal cache replay already supplies the old
    # proposals in order. Preserve a carried frontier on further retries.
    if len(origins) == len(snapshots) and not prior.get("carried_from"):
        return {}
    proposals = remap(space, items, prior["trace"])
    records = {row["tree"]: row for row in prior["trace"]}
    return {m: records[digest(space.render(m))] for m in proposals}


def bundled_python(spec):
    argv = spec.get("probe", {}).get("argv", [])
    return argv[:3] == ["{python}", "-I", "-B"] and argv[3:4] in (["{unittest}"], ["{pytest}"])


def _malformed(space, tree):
    """Identify a generated Python file the bundled interpreter cannot compile.

    A syntax rejection is a search decision, never an observation about tests.
    Use the actual file bytes including any encoding declaration.
    """
    for path, content in sorted(tree.items()):
        if not content or not path.endswith(".py") or content == space.base[path]:
            continue
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                compile(content.encode(), path, "exec", dont_inherit=True)
        except SyntaxError:
            return path
        except (ValueError, OverflowError, RecursionError):
            # No safe conclusion about the target result.
            continue
    return None


def solve(
    space,
    names,
    measure,
    *,
    budget=32,
    method="adaptive",
    seed=0,
    policy=None,
    seconds=None,
    reduce=False,
    memory=(),
    coverage=None,
    eager_profiles=False,
    preferences=None,
    partial_propagation=True,
    paired_bounds=True,
    selective=None,
    replay_poll=None,
    distance=False,
    isolate=None,
    separation_version=3,
    comparison_version=2,
    interactions=None,
    compact=False,
    map_tests=False,
    input_masks=None,
    screen_python=False,
    context=None,
    preservation_version=2,
):
    """The budget counts new proposals. Quick search includes history in this budget.

    measure(tree, role) returns {'passed': bitset or None, ...}. The bitset
    indexes names, and None indicates a broken or missing observation.
    """
    if budget < 0 or (seconds is not None and (not math.isfinite(seconds) or seconds <= 0)):
        raise ValueError("negative budget or invalid time limit")
    start = time.monotonic()
    target = (1 << len(names)) - 1
    polls = 0
    timed = seconds is not None or replay_poll is not None
    cutoff = None

    def expired():
        # With a monotonic clock, one integer describes the entire sequence
        # of scheduling decisions. Audit can substitute it for the clock.
        nonlocal polls, cutoff
        if not timed:
            return False
        if cutoff is None:
            polls += 1
            if polls == replay_poll or (
                seconds is not None and time.monotonic() - start >= seconds
            ):
                cutoff = polls
        return cutoff is not None

    active = method == "intervene"
    if input_masks is not None and not active:
        raise ValueError("a live probe needs intervention search")
    quick = method == "quick"
    experiments = method == "separate"
    if quick or experiments or active:
        method = "adaptive"
    preserve = method == "preserve"
    if preserve and (context is None or coverage or reduce or memory or preferences or timed):
        raise ValueError("preservation requires a separate bounded search")
    planner = None if preserve else Planner(space, target, method, seed, policy, compact=compact)
    seen = set()
    # The planner may rank an optimistic upper bound. A measurement
    # with deferred bits must already contain a definite failure.
    rows = {}
    unknown = {}
    aliases = {}
    distances = {}
    comparisons_seen = {}
    cache = {}
    trace = []
    rejected = []
    # Keep partially edited programs out of the measurement cache. Limit
    # planning on inputs where nearly every combination is malformed.
    max_rejections = 64
    originals = set(space.originals) if screen_python else set()

    def stop_proposing():
        return len(rejected) >= max_rejections or expired()

    def visit(mask, role, why):
        tree = space.render(mask)
        key = digest(tree)
        seen.add(mask)
        new = key not in cache
        if (
            screen_python
            and new
            and role in ("search", "reduce")
            and mask not in originals
            and (path := _malformed(space, tree)) is not None
        ):
            rejected.append(
                {"mask": mask, "tree": key, "path": path, "role": role, "decision": why}
            )
            return False
        if new:
            rec = measure(tree, role)
            cache[key] = rec
            trace.append({"mask": mask, "tree": key, "role": role, "decision": why, **rec})
        value = cache[key]["passed"]
        if value is not None and space.valid(mask):
            skipped = cache[key].get("unknown", 0)
            if skipped:
                if mask == 0 or (value & skipped) or (value | skipped) >= target:
                    raise ValueError("partial observation needs a known failure")
                unknown[mask] = skipped
                aliases.setdefault(key, []).append(mask)
            rows[mask] = value | skipped
            if detail := cache[key].get("comparison"):
                comparisons_seen[mask] = detail
            hint = cache[key].get("distance")
            if distance and not skipped and hint is not None:
                if (
                    not isinstance(hint, list)
                    or not 0 < len(hint) <= len(names)
                    or any(type(v) is not int or not 0 <= v <= LIMIT for v in hint)
                ):
                    raise ValueError("invalid distance evidence")
                distances[mask] = hint + [
                    0 if value & (1 << j) else LIMIT for j in range(len(hint), len(names))
                ]
        return new and not cache[key].get("cached", False)

    visit(0, "base", {})
    if 0 not in rows or rows[0] == target:
        return {
            "status": "broken_base" if 0 not in rows else "already_passes",
            "trace": trace,
            "attempts": 0,
            "elapsed": time.monotonic() - start,
            **({"deadline_poll": cutoff} if timed else {}),
            "winner": None,
            "residual": None,
            "exhaustive": False,
        }
    if not quick:
        for mask in dict.fromkeys(space.originals):
            if mask and (input_masks is None or mask in input_masks):
                visit(mask, "input", {})
    winner = next((m for m, v in rows.items() if v == target), None)
    status = "selected" if winner else "budget"
    if winner is None:
        for mask in memory:
            if mask in seen or not space.valid(mask) or digest(space.render(mask)) in cache:
                continue
            if visit(mask, "retained", {}):
                raise ValueError("retained trial must be a cached experiment")
            if rows.get(mask) == target:
                winner = mask
                status = "recovered"
                break
    attempts = 0
    initial = len(cache)
    progress = {}
    preservation = {}
    if preserve and winner is None and budget and all(r["passed"] is not None for r in trace):
        from .preservation import LIMIT as TRIAL_LIMIT
        from .preservation import search

        if unknown or not screen_python:
            raise ValueError("preservation needs complete Python checks")
        if type(preservation_version) is not int or preservation_version not in (1, 2):
            raise ValueError("unsupported preservation version")
        preservation = {"version": preservation_version}
        status = "no_proposal"
        for tree, origins, why in search(space, names, rows, context, preservation):
            if digest(tree) in cache:
                continue
            mask = space.register(tree, origins)
            attempts += int(visit(mask, "search", why))
            if mask not in rows:
                break
            if rows[mask] == target:
                winner, status = mask, "recovered"
                break
            if attempts >= budget or len(space.reconstructions) >= TRIAL_LIMIT:
                status = "budget"
                break
    design = None
    cold = False
    if interactions is None:
        interactions = active
    if interactions and winner is None and budget:
        # A cold start has no measured gain over the base. In this case
        # single-edit attributions have no positive evidence to build on.
        cold = not any(v & ~unknown.get(m, 0) & ~rows[0] for m, v in rows.items())
        if active or (cold and len(space.items) >= 4 and (target ^ rows[0]).bit_count() >= 2):
            design = Experiment.plan(space)
    if quick:
        from .quick import propose, schedule

        streams = schedule(space)
    if method == "adaptive" and isolate and winner is None and attempts < budget:
        limit = min(4, (budget + 1) // 2)
        for mask, why in join(space, names, isolate, rows, unknown, seen):
            if attempts >= limit or stop_proposing():
                break
            if digest(space.render(mask)) in cache:
                continue
            attempts += int(visit(mask, "search", why))
            if rows.get(mask) == target:
                winner = mask
                status = "recovered"
                break
    if preferences and winner is None and attempts < budget:
        # Reserve at least half of a multi-query budget (rounded down)
        # for the regular planner. Prior votes never contribute pass bits.
        for _ in range(min(8, (budget + 1) // 2, budget - attempts)):
            if stop_proposing():
                break
            complete = {m: v for m, v in rows.items() if m not in unknown}
            step = lessons.propose(planner, complete, seen, preferences)
            if step is None:
                break
            mask, why = step
            attempts += int(visit(mask, "search", why))
            if rows.get(mask) == target:
                winner = mask
                status = "recovered"
                break
    if (
        method == "adaptive"
        and (space.fragments or space.compositions)
        and winner is None
        and attempts < budget
    ):
        complete = {m: v for m, v in rows.items() if m not in unknown}
        limit = min(budget, attempts + min(8, (budget + 1) // 2))
        for mask, why in itertools.chain(
            overlays(space, complete), composition_proposals(space, complete, target)
        ):
            if attempts >= limit or stop_proposing():
                break
            if mask in seen or digest(space.render(mask)) in cache:
                continue
            attempts += int(visit(mask, "search", why))
            if why.get("offset") and mask in rows and mask not in unknown:
                complete[mask] = rows[mask]
            if rows.get(mask) == target:
                winner = mask
                status = "recovered"
                break
    if (
        method == "adaptive"
        and (space.propagated or space.project)
        and winner is None
        and attempts < budget
    ):
        for mask, why in propagation_proposals(
            space, rows, unknown, target, partial=partial_propagation
        ):
            if attempts >= budget or stop_proposing():
                break
            if mask in seen or digest(space.render(mask)) in cache:
                continue
            attempts += int(visit(mask, "search", why))
            if rows.get(mask) == target:
                winner = mask
                status = "recovered"
                break
    if method == "adaptive" and comparisons_seen and winner is None and attempts < budget:
        for mask, why in comparisons.experiments(
            space, rows, unknown, comparisons_seen, seen, target, names
        ):
            if attempts >= budget or stop_proposing():
                break
            attempts += int(visit(mask, "search", why))
            if rows.get(mask) == target:
                winner = mask
                status = "recovered"
                break
    if coverage and winner is None and attempts < budget:
        # Never treat optimistic deferred bits as execution evidence.
        candidates = sorted(
            (set(space.originals) | {0}) & rows.keys() - unknown.keys(),
            key=lambda m: (-rows[m].bit_count(), m),
        )[:32]

        def observe(mask):
            if stop_proposing():
                return None
            return coverage(space.render(mask), rows[mask])

        if map_tests and not any(v & ~unknown.get(m, 0) & ~rows[0] for m, v in rows.items()):
            from .trace_map import experiments as mapped

            for mask, why in mapped(
                space,
                rows,
                unknown,
                seen,
                target,
                observe,
                names=names,
                progress=progress if map_tests >= 2 else None,
                coupled=map_tests >= 3,
                live=input_masks is not None,
            ):
                if stop_proposing():
                    break
                attempts += int(visit(mask, "search", why))
                if rows.get(mask) == target:
                    winner = mask
                    status = "recovered"
                    break
                if attempts >= budget:
                    break

        if winner is not None or attempts >= budget or (map_tests and input_masks is not None):
            # Keep live work bounded to the four profiles allowed by the map.
            stream = ()
        elif eager_profiles:
            # Preserve offline replay of reports predating on-demand profiling.
            profiles = {}
            for m in candidates:
                if any(rows[m] & ~rows[n] and rows[n] & ~rows[m] for n in candidates):
                    hits = observe(m)
                    if hits is not None:
                        profiles[m] = hits
            stream = proposals(space, rows, profiles)
        else:
            stream = itertools.chain(
                on_demand(space, rows, candidates, observe),
                assignment_proposals(space, rows, unknown, target, observe),
                branch_proposals(space, rows, unknown, target, observe),
            )
        for mask, why in stream:
            if attempts >= budget or stop_proposing():
                break
            if mask in seen or digest(space.render(mask)) in cache:
                continue
            attempts += int(visit(mask, "search", why))
            if rows.get(mask) == target:
                winner = mask
                status = "recovered"
                break
            # Pulling the next proposal can itself spend a profile.
            if attempts >= budget:
                break
    while winner is None and not preserve and attempts < budget:
        if len(rejected) >= max_rejections:
            status = "no_proposal"
            break
        if expired():
            status = "time_limit"
            break
        step = None
        if design and cold:
            step = design.propose(space, rows, unknown, seen, target)
        if active and step is None and len(cache) - initial < 32:
            step = intervene(space, names, rows, unknown, seen)
        if design and not cold and step is None:
            step = design.propose(space, rows, unknown, seen, target)
        if quick and len(cache) - initial < 64:
            step = propose(space, names, rows, unknown, seen, streams)
        if experiments and step is None:
            # A replayed proposal advances the policy, even though it costs
            # nothing against the fresh-test budget. Counting only fresh work
            # can restart the first four experiments on every invocation.
            stage = len(cache) - initial if separation_version >= 3 else attempts
            if stage < 4:
                step = separate(space, names, rows, unknown, seen, isolate)
            elif stage < 64 and separation_version >= 2:
                if isolate:
                    step = separate(space, names, rows, unknown, seen, isolate)
                else:
                    step = locate(space, names, rows, unknown, seen)
        if step is None and distance and method == "adaptive":
            step = distance_proposal(space, rows, distances, seen)
        if step is None:
            step = planner.choose(rows, seen)
        if step is None:
            status = "no_proposal"
            break
        mask, why = step
        attempts += int(visit(mask, "search", why))
        if rows.get(mask) == target:
            winner = mask
            status = "recovered"
    if quick and winner is not None and winner in space.originals:
        status = "selected"
    first_winner = winner
    first_hit = attempts if winner is not None else None
    minimal = None
    if status == "recovered" and reduce:
        # Prefer to remove the largest source changes. Restart after each
        # successful deletion since interactions can make a prior test stale.
        while True:
            changed = False

            def weight(bit):
                edit = space.items[bit]
                return edit.end - edit.start + len(edit.text or "")

            for bit in sorted(bits(winner), key=weight, reverse=True):
                smaller = space.drop(winner, bit)
                if not space.valid(smaller):
                    continue
                if smaller not in seen:
                    if attempts >= budget or stop_proposing():
                        break
                    attempts += int(visit(smaller, "reduce", {"remove": bit, "from": winner}))
                if rows.get(smaller) == target:
                    winner = smaller
                    changed = True
                    break
            if not changed:
                break
        minimal = all(
            not space.valid(space.drop(winner, bit))
            or (space.drop(winner, bit) in rows and rows[space.drop(winner, bit)] != target)
            for bit in bits(winner)
        )
    residual = None
    exhaustive = planner is not None and planner.exhausted(rows)
    while winner is None:
        residual, query = refine(
            rows, unknown, names, exhaustive, compact=paired_bounds, match=paired_bounds
        )
        if query is None:
            if exhaustive:
                status = "exhausted"
            break
        if expired():
            exhaustive = False
            status = "inconclusive"
            break
        mask, reason = query
        tree = space.render(mask)
        key = digest(tree)
        decision = {"reason": reason}
        # The old public probe may have crashed before a later gate
        # rejected this program. Its bits are unknown as a block.
        retry = cache[key].get("inherited", {}).get("unavailable", False)
        name = next_check(rows, unknown, mask, reason, names) if selective and not retry else None
        remaining = 0
        role = "retry" if retry else "resolve"
        if name is None:
            result = measure(tree, role)
        else:
            decision["check"] = name
            remaining = unknown[mask] ^ (1 << names.index(name))
            result = selective(tree, name)
        actual = result["passed"]
        if actual is not None and (result.get("unknown", 0) != remaining or actual & remaining):
            raise ValueError("resolution did not measure the requested checks")
        trace.append(
            {
                "mask": mask,
                "tree": key,
                "role": role,
                "decision": decision,
                **result,
            }
        )
        for alternative in aliases[key]:
            skipped = unknown.pop(alternative)
            if actual is None:
                rows.pop(alternative)
            elif (actual ^ rows[alternative]) & ~skipped:
                raise ValueError("resolution contradicts a measured check")
            else:
                rows[alternative] = actual | remaining
                if remaining:
                    unknown[alternative] = remaining
        exhaustive = planner is not None and planner.exhausted(rows)
    # Only break an exact tie. A trace may guide a handoff, never change
    # its missing or preserved checks or its minimum-cardinality claim.
    if residual and progress and rows[residual["witness"]] == rows[progress["witness"]]:
        from .trace_map import advanced

        residual["witness"] = progress["witness"]
        residual["progress"] = advanced(space, progress)
    if (
        residual
        and comparisons_seen
        and rows[residual["witness"]] == rows[0]
        and (closer := comparisons.closest(rows, unknown, comparisons_seen, target, names))
    ):
        residual["witness"], residual["progress"] = closer
    if residual and comparisons_seen and comparison_version >= 2:
        detail = comparisons.focus(
            rows, unknown, comparisons_seen, target, names, residual["witness"]
        )
        if detail:
            residual["progress"] = detail
    # A broken probe could mask a success. It cannot support a negative claim.
    errors = [r["tree"] for r in trace if r["passed"] is None]
    if winner is None and errors and not exhaustive:
        status = "inconclusive"
    return {
        "status": status,
        "winner": winner,
        "first_winner": first_winner,
        "first_hit": first_hit,
        "single_deletion_minimal": minimal,
        "attempts": attempts,
        "trace": trace,
        "elapsed": time.monotonic() - start,
        **({"deadline_poll": cutoff} if timed else {}),
        "exhaustive": exhaustive,
        "residual": residual,
        "universe": len(planner.universe) if planner is not None and planner.complete else None,
        **({"preservation": preservation} if preservation else {}),
        "invalid_observations": errors,
        **({"syntax_screen": {"version": 1, "skipped": rejected}} if screen_python else {}),
    }


def _write(path, data):
    """Never replace existing evidence if another process has the same name."""
    with path.open("xb") as f:
        f.write(data)


def _account(ledger, snaps, measurements):
    runs = ledger.runs()
    known = {r["run"]: r["usd"] for r in runs if r["usd"] is not None}
    sources = {r["run"] for r in runs} | {s["run"] for s in snaps}
    unknown = sorted(sources - set(known))
    durations = {
        r["run"]: r["outcome"]["elapsed"]
        for r in runs
        if (r["outcome"] or {}).get("elapsed") is not None
    }
    untimed = sorted(sources - durations.keys())
    spans = [
        r["outcome"]["observed_span"]
        for r in runs
        if (r["outcome"] or {}).get("observed_span") is not None
    ]
    return {
        **accounting(runs),
        "runs": len(sources),
        "agent_elapsed_seconds": None if untimed else sum(durations.values()),
        "recorded_agent_seconds": sum(durations.values()),
        "untimed_runs": untimed,
        "observed_trace_span_seconds": sum(spans) if spans else None,
        "usage": {
            r["run"]: r["outcome"].get("usage") or r["outcome"].get("reported")
            for r in runs
            if r["outcome"] and (r["outcome"].get("usage") or r["outcome"].get("reported"))
        },
        "recorded_agent_usd": sum(known.values()),
        "unpriced_runs": unknown,
        "total_agent_usd": None if unknown else sum(known.values()),
        "recovery_model_calls": 0,
        "test_processes": sum(len(r["commands"]) for r in measurements),
        "test_wall_seconds": sum(r["elapsed"] for r in measurements),
    }


def profile_identity(fingerprint):
    return digest(["mosaic-line-coverage-v1", fingerprint])


def checked_profile(ledger, fingerprint, key, passed, event):
    raw = ledger.evidence(key, profile_identity(fingerprint), event)
    names = ledger.ws.spec["probe"]["names"]
    expected = {n: bool(passed & (1 << i)) for i, n in enumerate(names)}
    if raw["error"] or raw["checks"] != expected:
        return None
    return raw["hits"]


def recover(
    ledger,
    *,
    budget=32,
    method="adaptive",
    seed=0,
    reuse=False,
    reduce=True,
    repeat=2,
    policy=None,
    seconds=None,
    coverage=False,
    experience=None,
    propagate=False,
    compose=False,
    probe_tree=None,
):
    if repeat < 1:
        raise ValueError("at least one fresh confirmation required")
    start = time.monotonic()
    ws = ledger.ws
    if type(propagate) is not bool:
        raise ValueError("propagate must be a boolean")
    if type(compose) is not bool:
        raise ValueError("compose must be a boolean")
    fingerprint = ws.fingerprint()
    snaps = ledger.snapshots()
    space, masks, unique = assemble(
        ledger,
        snaps,
        assignments=coverage,
        simplify=coverage,
        propagate=propagate,
        compose=compose,
    )
    live_evidence = {}
    probe_inputs = None
    if probe_tree is not None:
        if method != "intervene" or not reuse or probe_tree not in unique:
            raise ValueError("live feedback needs a recorded snapshot and evidence reuse")
        # The worker pays for its edit. Other input trees need a full
        # measurement in this environment before they can join the panel.
        probe_inputs = [probe_tree]
        for oid in reversed(masks):
            if oid != probe_tree and oid in unique:
                prior = ledger.previous(oid, fingerprint)
                if prior and prior[1]["passed"] is not None and not prior[1].get("unknown"):
                    live_evidence[oid] = prior
                    probe_inputs.append(oid)
                    if len(probe_inputs) >= 32:
                        break
    observations = []
    partial = {}
    parent = None
    recalled = {}
    if reuse and method != "preserve":
        # A more recent miss may come from a smaller budget or a different
        # search space. Prefer a confirmed answer if it still renders.
        for parent in dict.fromkeys((ledger.latest(recovered_under=fingerprint), ledger.latest())):
            recalled = recall(ledger, parent, space, fingerprint, snaps)
            if probe_inputs is not None:
                recalled = {m: r for m, r in recalled.items() if not r.get("unknown")}
            if recalled:
                break
    saved = {row["tree"]: row for row in recalled.values()}
    scopes = {} if reuse and ws.spec.get("isolate") else None

    def measure(tree, role, patch=None, *, focus=None):
        prior = None
        oid = digest(tree)
        if role == "retained":
            source = saved[oid]
            record = ledger.evidence(oid, fingerprint, source)
            if record["passed"] != source["passed"] or record["passed"] is None:
                raise ValueError("prior search lacks a matching measurement")
            prior = source["evidence"], record
        elif role == "input" and probe_inputs is not None:
            # Freeze the panel. A newer partial run cannot cause an extra test.
            prior = live_evidence.get(oid)
        elif reuse and role in ("search", "input", "reduce"):
            prior = ledger.previous(oid, fingerprint)
            if probe_inputs is not None and prior and prior[1].get("unknown"):
                prior = None
        if prior is not None and prior[1]["passed"] is not None:
            seq, rec = prior
            cached = True
        else:
            if role == "resolve":
                source = partial[oid]
                earlier = ledger.evidence(oid, fingerprint, source)
                rec = evaluate(
                    ws, tree, observed=earlier["checks"], fingerprint=fingerprint, focus=focus
                )
                if focus is not None:
                    rec["focus"] = focus
                rec["extends"] = source
            else:
                rec = evaluate(
                    ws,
                    tree,
                    patch=patch,
                    fingerprint=fingerprint,
                    lazy=probe_inputs is None and role in ("input", "search", "reduce"),
                    scopes=scopes,
                )
            observations.append(rec)
            seq = ledger.measure(tree, fingerprint, rec)
            cached = False
        unknown = rec.get("unknown", 0)
        if unknown:
            partial[oid] = {"evidence": seq, "record_digest": digest(rec)}
        conflict = ledger.contradiction(oid, fingerprint, rec["passed"], unknown)
        if scopes is not None and not cached and not conflict and rec["passed"] is not None:
            # Cite a real command in this search, never a link to another reused answer.
            source = {"tree": oid, "evidence": seq, "record_digest": digest(rec)}
            for cmd in rec["commands"]:
                if "scope" in cmd:
                    name = cmd["check"]
                    scopes[name, cmd["scope"]] = rec["checks"][name], source
        return {
            "tree": oid,
            "passed": None if conflict else rec["passed"],
            "contradiction": conflict,
            "unknown": unknown,
            "evidence": seq,
            "record_digest": digest(rec),
            "cached": cached,
            "error": "contradictory measurements" if conflict else rec["error"],
            "checks": rec["checks"],
            **({"distance": rec["distance"]} if "distance" in rec else {}),
            **({"comparison": rec["comparison"]} if "comparison" in rec else {}),
            **({"source_errors": rec["source_errors"]} if rec.get("source_errors") else {}),
            "duration": 0 if cached else rec["elapsed"],
            **({"inherited": rec["inherited"]} if "inherited" in rec else {}),
            **({"shared": rec["shared"]} if "shared" in rec else {}),
        }

    if type(coverage) is not bool or (coverage and "probe" not in ws.spec):
        raise ValueError("coverage requires a compatible batch probe")
    profiles = {}

    def collect(tree, value):
        key = digest(tree)
        if key in profiles:
            return checked_profile(ledger, fingerprint, key, value, profiles[key])
        identity = profile_identity(fingerprint)
        prior = ledger.previous(key, identity) if reuse else None
        if prior and prior[1]["error"] is None:
            seq, rec = prior
            cached = True
        else:
            rec = profile(ws, tree, fingerprint=fingerprint)
            observations.append(rec)
            seq = ledger.measure(tree, identity, rec)
            cached = False
        item = {"evidence": seq, "record_digest": digest(rec), "cached": cached}
        profiles[key] = item
        usable = checked_profile(ledger, fingerprint, key, value, item)
        item["error"] = None if usable is not None else rec["error"] or "profile changed an outcome"
        return usable

    if policy and method != "adaptive":
        raise ValueError("policies apply only to adaptive recovery")
    if policy and (policy["version"] != 1 or ws.key in policy["tasks"]):
        raise ValueError("bad policy version or training task reused for evaluation")
    if experience is not None and method != "adaptive":
        raise ValueError("experience applies only to adaptive recovery")
    advice = lessons.preferences(space, experience, ws.key) if experience is not None else None
    interactions = method in ("intervene", "separate") or (
        method == "adaptive"
        and not any(
            (
                policy,
                coverage,
                advice,
                propagate,
                compose,
                ws.spec.get("isolate"),
                ws.spec.get("probe", {}).get("distance"),
            )
        )
    )
    context = None
    if method == "preserve":
        from .preservation import measured

        if not bundled_python(ws.spec) or coverage or compose or propagate or ws.spec.get("checks"):
            raise ValueError("use preservation alone with a bundled Python runner")
        reduce = False
        context = measured(ledger, fingerprint, observations, reuse)
    result = solve(
        space,
        ws.names,
        measure,
        context=context,
        budget=budget,
        method=method,
        reduce=reduce,
        seed=seed,
        policy=policy["order"] if policy else None,
        seconds=seconds,
        memory=recalled,
        input_masks={masks[k] for k in probe_inputs} if probe_inputs is not None else None,
        interactions=interactions,
        compact=interactions,
        map_tests=3 if coverage else 0,
        coverage=collect if coverage else None,
        preferences=advice,
        isolate=ws.spec.get("isolate"),
        distance=ws.spec.get("probe", {}).get("distance", False),
        selective=lambda tree, name: measure(tree, "resolve", focus=name),
        screen_python=bundled_python(ws.spec),
    )
    winner = result["winner"]
    residual = result["residual"]
    chosen = winner if winner is not None else residual["witness"] if residual else None
    result.update(
        version=1,
        diagnosis="selective-v3",
        task=ws.key,
        base=ws.revision,
        names=ws.names,
        method=method,
        reduce=reduce,
        seed=seed,
        budget=budget,
        seconds=seconds,
        policy=digest(policy) if policy else None,
        policy_order=policy["order"] if policy else {},
        snapshots=[{**s, "mask": masks[s["tree"]]} for s in snaps],
        edits={str(b): asdict(e) for b, e in space.items.items()},
        wrappers={str(b): q for b, q in space.wrappers.items()},
        exchanges={str(b): list(pair) for b, pair in space.swaps.items()},
        inversions={str(b): list(pair) for b, pair in space.recipes.items()},
        conflicts={str(b): c for b, c in space.conflicts.items() if c},
        hints={str(b): c for b, c in space.hints.items()},
        requires=ws.spec.get("requires", {}),
        confirmations=[],
        fingerprint=fingerprint,
    )
    patch = None
    if chosen is not None:
        tree = space.render(chosen)
        patch = ws.patch(tree)
        expected = next(
            row["passed"] for row in reversed(result["trace"]) if row["tree"] == digest(tree)
        )
        for _ in range(repeat):
            rec = measure(tree, "confirm", patch)
            result["confirmations"].append(rec)
            if rec["passed"] != expected or fingerprint != ws.fingerprint():
                result.update(status="unstable", winner=None, residual=None)
                patch = None
                break
        else:
            result["tree"] = digest(tree)
            result["patch_sha256"] = digest(patch)
            result["donors"] = {
                str(b): sorted({s["run"] for s in snaps if masks[s["tree"]] & b})
                for b in bits(space.inputs(chosen))
            }
            if winner is not None:
                failed = {
                    r["tree"]
                    for r in result["trace"]
                    if (r["role"] == "input" or method == "quick")
                    and r["passed"] not in (None, ws.target)
                }
                failed_all = unique - {digest(ws.base)} <= failed
                if space.matches_excerpt(tree):
                    result["excerpt_match"] = True
                result["new_over_failed_pool"] = bool(
                    unique
                    and digest(tree) not in unique
                    and failed_all
                    and not result.get("excerpt_match")
                )
                by_run = {}
                for s in snaps:
                    by_run[s["run"]] = by_run.get(s["run"], 0) | masks[s["tree"]]
                result["cross_run_required"] = not any(
                    (mask & space.inputs(chosen)) == space.inputs(chosen)
                    for mask in by_run.values()
                )
    if result.get("donors"):
        contributing = {run for runs in result["donors"].values() for run in runs}
        starts = {
            r["run"]: r["outcome"]["start_tree"]
            for r in ledger.runs()
            if r["run"] in contributing
            and (r["outcome"] or {}).get("start_tree")
            and r["outcome"]["start_tree"] != digest(ws.base)
        }
        if starts:
            result["handoff_starts"] = starts
    if any(r.get("comparison") for r in result["trace"]):
        result["comparison_version"] = 2
    result["cost"] = _account(ledger, snaps, observations)
    if probe_inputs is not None:
        result["live"] = {"tree": probe_tree, "inputs": probe_inputs}
    if method == "quick" or probe_inputs is not None:
        inputs = unique - {digest(ws.base)}
        known = {r["tree"] for r in result["trace"] if r["passed"] is not None}
        result["cost"]["history_programs"] = len(inputs)
        result["cost"]["unmeasured_history"] = len(inputs - known)
    if method == "separate":
        result["separation_version"] = 3
    if interactions:
        result["interaction_version"] = 2
    if ws.spec.get("isolate"):
        result["isolate"] = ws.spec["isolate"]
        result["cost"]["shared_checks"] = sum(len(r.get("shared", {})) for r in observations)
    if ws.spec.get("probe", {}).get("distance"):
        result["distance_version"] = 1
        result["cost"]["distance_queries"] = sum(
            r["decision"].get("arm") == "distance" and not r["cached"] for r in result["trace"]
        )
    if space.excerpts:
        result["cost"]["distinct_excerpts"] = len(space.excerpts)
    if space.fragments:
        result["cost"]["distinct_fragments"] = len(space.fragments)
        result["cost"]["fragment_queries"] = sum(
            r["decision"].get("arm") == "fragment" and not r["cached"] for r in result["trace"]
        )
    if compose:
        result["composition_version"] = 5
        result["compositions"] = {str(b): site for b, site in space.compositions.items()}
    if propagate:
        result["propagation_version"] = 7
        result["propagated"] = {str(b): site for b, site in space.propagated.items()}
    if experience is not None:
        result["experience"] = experience
        result["cost"]["experience_matches"] = len(advice)
        result["cost"]["experience_queries"] = lessons.queries(result["trace"])
    if coverage:
        result["profile_plan"] = "on-demand-v3"
        result["map_version"] = 3
        result["branches"] = {str(bit): site for bit, site in space.branches.items()}
        result["assignments"] = {str(bit): list(data) for bit, data in space.assignments.items()}
        result["profiles"] = profiles
        result["cost"]["profiles"] = len(profiles)
        result["cost"]["profile_errors"] = sum(r["error"] is not None for r in profiles.values())
    result["cost"]["deferred_commands"] = sum(
        r.get("unknown", 0).bit_count()
        for r in result["trace"]
        if not r["cached"] and r["role"] != "resolve"
    )
    result["cost"]["resumed_commands"] = sum(
        len(r["commands"]) for r in observations if "extends" in r
    )
    result["cost"]["resolutions"] = sum(r["role"] in ("resolve", "retry") for r in result["trace"])
    result["cost"]["inherited_rejections"] = sum("inherited" in row for row in result["trace"])
    result["cost"]["cache_hits"] = sum(row["cached"] for row in result["trace"])
    retained = sum(row["role"] == "retained" for row in result["trace"])
    result["cost"]["retained_trials"] = retained
    if retained:
        result["carried_from"] = parent
    if result["status"] in ("broken_base", "unstable", "inconclusive"):
        result["handoff_version"] = 3
    elif result["residual"]:
        result["handoff_version"] = 2
        proof = certificate(
            space, ws.names, ws.spec.get("isolate"), result["trace"], result["residual"]
        )
        if proof:
            result["scope_certificate"] = proof
    ws.require_fingerprint(fingerprint)
    result["wall_seconds"] = time.monotonic() - start
    out = ledger.state / "results" / digest(result)[:20]
    out.mkdir(parents=True, exist_ok=False)
    if patch is not None:
        _write(out / ("solution.patch" if winner is not None else "witness.patch"), patch)
        if residual and result["status"] != "inconclusive":
            task = handoff(ledger, result, space)
            _write(out / "next.json", (canonical(task) + "\n").encode())
    if result.get("handoff_version") == 3 and (task := recheck(ledger, result)):
        _write(out / "recheck.json", (canonical(task) + "\n").encode())
    _write(out / "report.json", (canonical(result) + "\n").encode())
    ledger.publish(
        out.name, recovered_under=fingerprint if result["status"] == "recovered" else None
    )
    return result, out


def recheck(ledger, report):
    """Give unavailable measurements a replay route, never an agent handoff."""
    commands = ["mosaic", "--state", str(ledger.state)]
    tasks = {}
    events = [r for r in report["trace"] if r["passed"] is None]
    if report["status"] == "unstable":
        events.extend(report["confirmations"][-1:])
    for row in list(events):
        conflict = row.get("contradiction") or {}
        if "scope" in conflict:
            events.extend((conflict, conflict["against"]))
    for row in events:
        oid = row["tree"]
        tasks[oid] = {
            "tree": oid,
            "evidence": row["evidence"],
            "inspect": [*commands, "inspect", "--evidence", str(row["evidence"])],
            "verify": [*commands, "verify", "--tree", oid, "--repeat", "2"],
        }
    if tasks:
        return {
            "task": report["task"],
            "report": digest(report),
            "status": report["status"],
            "programs": list(tasks.values()),
        }
    return None


def handoff(ledger, result, space=None):
    ws = ledger.ws
    residual = result["residual"]
    witness_row = next(row for row in reversed(result["trace"]) if row["tree"] == result["tree"])
    card = {
        "goal": ws.spec["goal"],
        "search_status": result["status"],
        "evidence": [
            "mosaic",
            "--state",
            str(ledger.state),
            "inspect",
            "--evidence",
            str(witness_row["evidence"]),
        ],
        "base": ws.revision,
        "task": ws.key,
        "tree": result["tree"],
        "patch_sha256": result["patch_sha256"],
        "paths": ws.spec["paths"],
        "requires": ws.spec.get("requires", {}),
        **({"isolate": ws.spec["isolate"]} if "isolate" in ws.spec else {}),
        **residual,
        **(
            {"scope_certificate": result["scope_certificate"]}
            if "scope_certificate" in result
            else {}
        ),
        "check": ["mosaic", "--state", str(ledger.state), "verify", "--worktree", "."],
    }
    if witness_row.get("source_errors"):
        card["source_errors"] = witness_row["source_errors"]
    if result.get("handoff_version") == 2:
        path = ledger.state / "results" / digest(result)[:20] / "next.json"
        card["reproduce"] = ["mosaic", "--state", str(ledger.state), "reproduce", str(path)]
        card["contrast"] = contrast(result["trace"], ws.names, residual, space.valid)
        info = result.get("preservation", {})
        if info.get("blocked") and result["tree"] == info["programs"][1]:
            card["shared_contexts"] = info["blocked"]
    return card


def verify(ledger, tree, repeat=1, *, patch=None):
    if repeat < 1:
        raise ValueError("positive repeat required")
    ws = ledger.ws
    results = []
    fingerprint = ws.fingerprint()
    for _ in range(repeat):
        record = evaluate(ws, tree, patch=patch, fingerprint=fingerprint)
        ledger.measure(tree, fingerprint, record)
        results.append(record)
    return {
        "tree": digest(tree),
        "passed": ws.admissible(tree) and all(r["passed"] == ws.target for r in results),
        "admissible": ws.admissible(tree),
        "runs": results,
    }
