"""Run a local program repair experiment under Mosaic's ordinary ledger."""

from __future__ import annotations

import json
import time
from pathlib import Path

from .context_probe import MAX_TESTS
from .cuts import request, select
from .execution import _checked, _unique
from .restoration import plan, propose, static
from .workspace import canonical, digest, read_tree

PROBE = Path(__file__).with_name("context_probe.py")
LIMIT = 16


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
        code = digest(PROBE.read_bytes())
        key = identity(fp, spec, code)
        cached = ledger.previous(digest(tree), key) if reuse else None
        if cached:
            seq, record = cached
        else:
            record = observe(ledger.ws, tree, spec, fp)
            if digest(PROBE.read_bytes()) != code:
                raise ValueError("context probe changed")
            observations.append(record)
            seq = ledger.measure(tree, key, record)
        event = {
            "evidence": seq,
            "record_digest": digest(record),
            "cached": bool(cached),
            "probe": code,
        }
        return record, event

    return profile


def recorded(ledger, report, charge):
    def profile(tree, spec):
        event = report["preservation"]["event"]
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
    versions, sites, programs = plan(*versions)
    info["sites"] = len(sites)

    def choices():
        spec = request(sites)
        if not any(spec):
            yield from static(sites)
            return
        record, event = profile(versions[1], spec)
        expected = {name: bool(new_score & (1 << j)) for j, name in enumerate(names)}
        if canonical(record["checks"]) != canonical(expected):
            raise ValueError("tracing changed a verdict, check the test environment")
        options, stats = select(sites, record["hits"], new_score, names)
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
    for tree, why in trials(versions, rows[left], rows[right], names, context, info):
        yield tree, left | right, {"arm": "preserve", **why}
