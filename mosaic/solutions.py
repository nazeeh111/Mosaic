"""Provide a common, checked view for review, independent grading and refinement.

A combined function is a generated tree, never an edit mask in the old
search. Keep the parent report intact and cite the new receipt separately.
"""

from __future__ import annotations

from pathlib import Path

from .audit import _read, _require, validated
from .workspace import digest


def checked(ledger, path):
    path = Path(path).resolve()
    folder = path.parent
    if folder.parent not in {ledger.state / "branches", ledger.state / "combinations"}:
        return validated(ledger, path)

    if folder.parent.name == "branches":
        from .call_repair import replay

        data = replay(ledger, path)
        key = data["parent"]
        rows = [r for r in data["records"] if r["role"] in ("trial", "contribution")]
        providers = data.get("contributors")
        if providers is None and data.get("contribution"):
            job = data["decisions"][-1]["specialist"]
            providers = (
                [data["programs"][job["fallback"]], data["contribution"]]
                if job["when"]
                else [data["contribution"]]
            )
    else:
        from .combination_audit import audit

        audit(ledger, path)
        data = _read(path)
        key = data["report"]
        rows = [t for t in data.get("trials", []) if t["runs"]]
        providers = sorted({k for group in rows[-1]["terms"] for k in group}) if rows else []
    _require(
        path.name == "report.json"
        and digest(data)[:20] == folder.name
        and data["status"] == "passed"
        and rows
        and providers,
        "expected a passing combination",
    )
    ledger.report(key)
    _, parent, space, _ = validated(ledger, ledger.state / "results" / key / "report.json")
    fp = parent["fingerprint"]
    ws = ledger.ws
    trace = parent["trace"][:]
    for r in rows:
        event = r["runs"][-1]
        measurement = ledger.evidence(r["tree"], fp, event)
        trace.append(
            {
                "tree": r["tree"],
                "role": "combination",
                **event,
                "passed": measurement["passed"],
                "checks": measurement["checks"],
            }
        )
    oid = trace[-1]["tree"]
    tree = ledger.tree(oid)
    raw = (folder / "solution.patch").read_bytes()
    _require(
        trace[-1]["passed"] == ws.target and ws.admissible(tree) and ws.patch(tree) == raw,
        "solution patch",
    )

    snapshots = parent["snapshots"]
    submitted = {s["tree"] for s in snapshots}
    failed = {
        r["tree"]
        for r in parent["trace"]
        if r["passed"] not in (None, ws.target) and not r.get("unknown")
    }
    # A specialist can be correct only on one region. It was never tested
    # independently. A gate must not promote that into a pool novelty claim.
    novel = bool(
        submitted
        and oid not in submitted
        and submitted <= failed
        and not space.matches_excerpt(tree)
        and "contribution" not in data
    )
    report = {
        "assembly": folder.parent.name,
        "source_report": key,
        "receipt": digest(data),
        "base": ws.revision,
        "task": ws.key,
        "status": "recovered",
        "tree": oid,
        "fingerprint": fp,
        "snapshots": snapshots,
        "trace": trace,
        "new_over_failed_pool": novel,
        "patch_sha256": digest(raw),
    }
    attribution = {
        "programs": providers,
        "submitted_by": {
            k: sorted({s["run"] for s in snapshots if s["tree"] == k}) for k in providers
        },
        "additional_implementation": "contribution" in data,
    }
    return {"contributors": attribution}, report, space, None


def live_source(ledger, report):
    """Pin review to the current search, including a repeat of the same failed pool."""
    if "assembly" not in report:
        return digest(report)[:20]
    key = report["source_report"]
    current = ledger.latest()
    if report["assembly"] == "branches" and current and current != key:
        from .call_repair import source

        # A retry can confirm the earlier receipt after a new first stage.
        # Do not reparent that receipt or accept a new run with identical code.
        later, _ = source(ledger, current)
        if (
            report["fingerprint"] == later["fingerprint"]
            and report["snapshots"] == later["snapshots"]
        ):
            return current
    return key
