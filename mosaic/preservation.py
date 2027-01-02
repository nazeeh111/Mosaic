"""Run a local program repair experiment under Mosaic's ordinary ledger."""

from __future__ import annotations

import json
import time
import warnings
from pathlib import Path

from .context_probe import MAX_TESTS
from .cuts import request, select
from .execution import _checked, _unique
from .restoration import plan, propose, static
from .workspace import canonical, digest, read_tree

PROBE = Path(__file__).with_name("point_probe.py")
FACTS = PROBE.with_name("context_probe.py")
LIMIT = 16


def probe_code():
    return digest([digest(p.read_bytes()) for p in (PROBE, FACTS)])


def mark(tree, sites):
    """Write markers only in a disposable profile tree, never in a proposal.

    A false-valued marker on the left of 'or' runs exactly when the
    expression on its right would run. This respects short-circuiting,
    repeated visits and side effects in earlier operands.
    """
    instrumented = tree.copy()
    spec = request(sites)
    prefix = "_mosaic_" + digest(tree)[:16] + "_"
    for i in sorted(range(len(sites)), key=lambda i: -sites[i].spans[1].start):
        if not spec[i]:
            continue
        token = prefix + str(i)
        site = sites[i]
        span = site.spans[1]
        path = site.path
        body = instrumented[path]
        marker = f"(lambda {token}=None: None)()"
        if site.kind == "expression":
            replacement = f"({marker} or ({span.read(body)}))"
            body = body[: span.start] + replacement + body[span.end :]
        else:
            newline = "\r\n" if "\r\n" in body else "\n"
            body = body[: span.start] + span.pad + marker + newline + body[span.start :]
        if _invalid(body, path):
            spec[i] = None
            continue
        instrumented[path] = body
        spec[i].append(token)
    return instrumented, spec


def _invalid(text, path):
    if text and path.endswith(".py"):
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", SyntaxWarning)
                compile(text.encode(), path, "exec", dont_inherit=True)
        except (ValueError, SyntaxError, RecursionError, OverflowError):
            return True
    return False


def identity(fp, spec, code):
    return digest(["mosaic-context-v1", fp, spec, code])


def observe(ws, tree, spec, fingerprint):
    argv = ws.spec["probe"]["argv"]
    args = [*argv[:3], str(PROBE), argv[3][1:-1], *argv[4:]]
    payload = canonical({"names": ws.names, "paths": spec})
    if len(payload.encode()) > 64_000:
        raise ValueError("test roster and preservation sites exceed 64 KB")
    begin = time.monotonic()
    with ws.checkout(tree) as root:
        cmd = _checked(
            ws, fingerprint, root, args, env={"MOSAIC_COVERAGE": payload}, output_limit=4_000_000
        )
        if (
            cmd["status"] != "exit"
            or cmd["exit"]
            or cmd["truncated"]
            or read_tree(root, ws.base) != tree
        ):
            raise ValueError(
                "incomplete context profile, check the test runner and observation limits"
            )
        result = json.loads(cmd["stdout"], object_pairs_hook=_unique)
    cmd["stdout"] = digest(cmd["stdout"])
    return {
        "checks": result["checks"],
        "hits": result["hits"],
        "commands": [cmd],
        "elapsed": time.monotonic() - begin,
    }


def measured(ledger, fp, observations, reuse):
    def profile(tree, spec):
        code = probe_code()
        key = identity(fp, spec, code)
        cached = ledger.previous(digest(tree), key) if reuse else None
        if cached:
            seq, record = cached
        else:
            record = observe(ledger.ws, tree, spec, fp)
            if probe_code() != code:
                raise ValueError("context probe changed")
            observations.append(record)
            seq = ledger.measure(tree, key, record)
        event = {
            "evidence": seq,
            "record_digest": digest(record),
            "cached": bool(cached),
            "probe": code,
            "tree": digest(tree),
        }
        return record, event

    return profile


def recorded(ledger, report, charge):
    def profile(tree, spec):
        event = report["preservation"]["event"]
        if report["preservation"]["version"] >= 2 and event.get("tree") != digest(tree):
            raise ValueError("different instrumented tree")
        key = identity(report["fingerprint"], spec, event["probe"])
        record = ledger.evidence(digest(tree), key, event)
        charge(event, record)
        return record, event

    return profile


def choose(space, rows, target):
    """Prefer a complementary base, then another submitted version."""
    # Deduplicate equivalent outcomes. The first version is stable across a retry.
    anchors = {}
    for mask in (0, *space.originals):
        if mask in rows:
            anchors.setdefault(rows[mask], mask)
    if not rows or 0 not in rows:
        return None
    ordered = sorted(
        (p for p in anchors if p & ~rows[0] and p != target),
        key=lambda p: (-p.bit_count(), anchors[p].bit_count(), p),
    )
    for preferred in (True, False):
        for current in ordered[:256]:
            for previous, mask in anchors.items():
                if (mask == 0) == preferred and previous | current == target:
                    return mask, anchors[current]
    return None


def trials(versions, old_score, new_score, names, profile, info):
    """Lazy so a simple repair need not pay for the profile."""
    if old_score | new_score != (1 << len(names)) - 1:
        raise ValueError("need complementary outcomes")
    version = info.get("version", 1)
    versions, sites, programs = plan(*versions)
    info["sites"] = len(sites)

    def choices():
        program, spec = mark(versions[1], sites) if version >= 2 else (versions[1], request(sites))
        if not any(spec):
            yield from static(sites)
            return
        record, event = profile(program, spec)
        expected = {name: bool(new_score & (1 << j)) for j, name in enumerate(names)}
        if canonical(record["checks"]) != canonical(expected):
            raise ValueError("tracing changed a verdict, check the test environment")
        options, stats = select(sites, record["hits"], new_score, names, distinguish=version >= 2)
        info.update(event=event, **stats)
        yield from options

    for tree, why in propose(versions, sites, choices(), programs):
        info.update(skipped=programs.skipped, duplicates=programs.duplicates)
        yield tree, why
    info.update(skipped=programs.skipped, duplicates=programs.duplicates)


def search(space, names, rows, context, info):
    if len(names) > MAX_TESTS:
        raise ValueError(f"preservation supports up to {MAX_TESTS} checks")
    pair = choose(space, rows, (1 << len(names)) - 1)
    if pair is None:
        info["reason"] = "no complementary versions"
        return
    left, right = pair
    versions = (space.render(left), space.render(right))
    info["programs"] = list(map(digest, versions))
    current = info.get("version", 1) >= 2
    if current:
        # A passing test may never import an unfinished file. Discard
        # that edit from generated programs, without changing the measured
        # originals or attributing its contents to another worker.
        discard = {
            p: text
            for p, text in space.base.items()
            if versions[0][p] != versions[1][p] and any(_invalid(v[p], p) for v in versions)
        }
        if discard:
            info["reset_to_base"] = sorted(discard)
            if any(_invalid(v, p) for p, v in discard.items()):
                info["reason"] = "incomplete Python in the base. Narrow the editable files"
                return
            versions = tuple(t | discard for t in versions)
    for tree, why in trials(versions, rows[left], rows[right], names, context, info):
        origins = left | right
        if current:
            if why["kind"] in ("overlap", "fallback"):
                origins = right
            for path, text in tree.items():
                if text == space.base[path]:
                    origins &= ~space.paths[path]
            if not origins:
                continue
        yield tree, origins, {"arm": "preserve", **why}


def tied(info, decision):
    """Only conditions indistinguishable on the recorded winning site."""
    for group in info.get("ties", ()):
        if group["site"] == decision.get("site"):
            expressions = [group["guard"], *group["alternatives"]]
            if decision.get("guard") in expressions:
                return [x for x in expressions if x != decision["guard"]]
    return []


def alternatives(ledger, report, space):
    """Materialize rivals for an explicit challenge. None inherit a passing verdict."""
    from .splices import locate

    info = report["preservation"]
    decision = next(row["decision"] for row in report["trace"] if row["tree"] == report["tree"])
    rivals = tied(info, decision)
    if not rivals:
        return
    discard = {p: space.base[p] for p in info.get("reset_to_base", ())}
    versions = tuple(ledger.tree(oid) | discard for oid in info["programs"])
    site = locate(*versions)[decision["site"]]
    for guard in rivals:
        tree = site.render(versions, 1, guard)
        if not _invalid(tree[site.path], site.path):
            yield space.register(tree, space.inputs(report["winner"]))
