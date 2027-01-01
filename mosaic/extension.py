"""Strengthen a local contract without discarding the old negative evidence."""

from __future__ import annotations

import json
import shutil
import tempfile
import time
from pathlib import Path

from .diagnosis import _conflict, labels
from .ledger import Ledger
from .solutions import checked, live_source
from .workspace import canonical, digest, expand, validate_spec


def gate_names(public, checks):
    """Preserve every public name and keep independent gate checks distinct."""
    used = set(public)
    mapped = {}
    for name in sorted(checks):
        target = name
        while target in used or (target != name and target in checks):
            target = "gate/" + target
        used.add(target)
        mapped[name] = target
    return mapped


def rejection_cover(table):
    """Hit each observed false positive using only individually runnable checks."""
    if not table:
        raise ValueError("expected at least one rejected public pass")
    names = sorted(next(iter(table.values())))
    misses = []
    for checks in table.values():
        if (
            sorted(checks) != names
            or any(type(v) is not bool for v in checks.values())
            or all(checks.values())
        ):
            raise ValueError("expected the same complete rejecting checks for each tree")
        misses.append(sum(1 << i for i, n in enumerate(names) if not checks[n]))
    core, proved = _conflict(misses, compact=True)
    return {
        "checks": labels(core, names),
        "minimum_cardinality": proved,
        "blocked": sorted(table),
    }


def stronger(spec, extra, *, isolate=None):
    """Only add independent individual commands. Old names retain their meaning."""
    if not isinstance(extra, dict) or not extra or set(extra) & set(validate_spec(spec)):
        raise ValueError("expected new check names mapped to command arrays")
    combined = {
        **spec,
        "checks": {**spec.get("checks", {}), **extra},
        "defer": sorted([*spec.get("defer", []), *extra]),
    }
    if isolate:
        if not isolate.keys() <= extra.keys():
            raise ValueError("cannot change the scope of an existing check")
        combined["isolate"] = {**spec.get("isolate", {}), **isolate}
    validate_spec(combined)
    commands = [*spec.get("checks", {}).values()]
    if "probe" in spec:
        commands.append(spec["probe"]["argv"])
    seen = {tuple(expand(argv)) for argv in commands}
    for argv in extra.values():
        key = tuple(expand(argv))
        if key in seen:
            raise ValueError("a new check repeats an existing command")
        seen.add(key)
    return combined


def rejection(names, event, parent, position, proof=None):
    # Discard all output from a failed probe. Independent commands can
    # still reject those bytes, never fill in the missing public answers.
    if event.get("contradiction"):
        return None
    checks = {} if event["passed"] is None else event["checks"].copy()
    origin = {"report": parent, "position": position}
    if proof is not None and event["tree"] in proof["columns"]:
        extra = proof["columns"][event["tree"]]
        if (
            not extra
            or set(extra) != set(proof["added"])
            or checks.keys() & extra.keys()
            or not all(type(v) is bool for v in extra.values())
        ):
            raise ValueError("inconsistent gate projection")
        checks.update(extra)
        origin["gate"] = digest(proof)
    if False not in checks.values():
        return None
    if not checks.keys() <= set(names):
        raise ValueError("only measured failures can cross a contract change")
    if event["passed"] is None or event.get("inherited", {}).get("unavailable"):
        origin["unavailable"] = True
    return {
        "checks": checks,
        "passed": sum(1 << i for i, n in enumerate(names) if checks.get(n)),
        "unknown": sum(1 << i for i, n in enumerate(names) if n not in checks),
        "error": None,
        "commands": [],
        "elapsed": 0,
        "inherited": origin,
    }


def validate_inherited(ledger, oid, record):
    """Recompute the projection from the sealed report, including reordered bits."""
    origin = record["inherited"]
    basis = ledger.db.execute("SELECT value FROM meta WHERE key='basis'").fetchone()
    if not basis:
        raise ValueError("missing source report")
    data = json.loads(basis[0])
    report = data["report"]
    position = origin["position"]
    ws = ledger.ws
    if (
        digest(report) != origin["report"]
        or report["base"] != ws.revision
        or report["task"] != digest([ws.revision, data["spec"]])
        or stronger(data["spec"], data["added"], isolate=(data.get("gate") or {}).get("isolate"))
        != ws.spec
        or not 0 <= position < len(report["trace"])
    ):
        raise ValueError("inherited evidence has a different source or contract")
    event = report["trace"][position]
    proof = data.get("gate")
    if proof is not None and (
        proof["added"] != data["added"] or proof["report"] != origin["report"]
    ):
        raise ValueError("inherited gate differs from its source")
    if (
        event["tree"] != oid
        or rejection(ws.names, event, origin["report"], position, proof) != record
    ):
        raise ValueError("inherited evidence differs from its source")


def extend(ledger, report_path, extra, destination, *, gate=None, reviewed=None):
    """Create a separate task. The caller still has to opt in to --reuse."""
    dest = Path(destination).absolute()
    if dest.exists() or dest.is_symlink():
        raise ValueError("extension needs a new state directory")
    _, report, _, _ = checked(ledger, report_path)
    parent = digest(report)
    current_id = live_source(ledger, report)
    proof = None
    isolate = {}
    if gate is not None:
        observer, identity, columns = gate
        scopes = observer.spec.get("isolate", {})
        if scopes:
            mapping = gate_names(ledger.ws.names, observer.spec["checks"])
            isolate = {mapping[n]: paths for n, paths in scopes.items() if mapping[n] in extra}
        proof = {
            "report": parent,
            "fingerprint": identity,
            "added": extra,
            "columns": columns,
            "joined": time.time(),
            **({"isolate": isolate} if isolate else {}),
        }
    spec = stronger(ledger.ws.spec, extra, isolate=isolate)
    if report["status"] in {
        "unstable",
        "broken_base",
        "inconclusive",
    }:
        raise ValueError("expected a stable source report")
    snapshots = [{k: v for k, v in s.items() if k != "mask"} for s in report["snapshots"]]

    def current():
        if gate is not None:
            observer.require_fingerprint(identity)
        if (
            not ledger.current(current_id, snapshots)
            or report["fingerprint"] != ledger.ws.fingerprint()
        ):
            raise ValueError("source report superseded or environment changed")
        if any(
            not r["outcome"] or r["outcome"].get("status") == "interrupted" for r in ledger.runs()
        ):
            raise ValueError("unresolved worker in parent task")

    current()
    ws = ledger.ws
    rows = {row["tree"]: i for i, row in enumerate(report["trace"])}
    exported = 0
    with tempfile.TemporaryDirectory(prefix="mosaic-stage-") as tmp:
        staging = Path(tmp)
        with Ledger(staging, ws.repo, spec, ws.revision) as child:
            fingerprint = child.ws.fingerprint()
            with child.db:
                child.db.execute(
                    "INSERT INTO meta VALUES ('basis',?)",
                    (
                        canonical(
                            {"report": report, "spec": ws.spec, "added": extra, "gate": proof}
                        ),
                    ),
                )
                child.db.executemany(
                    "INSERT INTO runs VALUES (?,?,?,?,?,?)", ledger.db.execute("SELECT * FROM runs")
                )
                for s in snapshots:
                    child._insert(
                        s["run"],
                        s["label"],
                        ledger.observation(s),
                        s.get("fragment"),
                        seq=s["seq"],
                        at=s["at"],
                    )
                for oid, i in rows.items():
                    event = report["trace"][i]
                    if event["role"] == "base":
                        continue
                    raw = rejection(child.ws.names, event, parent, i, proof)
                    if raw is None:
                        continue
                    if ledger.contradiction(
                        oid, report["fingerprint"], event["passed"], event.get("unknown", 0)
                    ):
                        raise ValueError("contradictory source measurements")
                    child._put(ledger.tree(oid))
                    (observed,) = ledger.db.execute(
                        "SELECT at FROM evidence WHERE seq=?", (event["evidence"],)
                    ).fetchone()
                    if "gate" in raw["inherited"]:
                        observed = proof["joined"]
                    child.db.execute(
                        "INSERT INTO evidence(tree,fingerprint,at,record) VALUES(?,?,?,?)",
                        (oid, fingerprint, observed, canonical(raw)),
                    )
                    exported += 1
            approved = {}
            if reviewed is not None:
                from .execution import evaluate

                # A program discovered during review is never an original
                # submission. Reapply the patch against the new contract.
                raw = child.ws.patch(reviewed)
                if not raw:
                    raise ValueError("a reviewed patch must change the base")
                commands = 0
                checks = []
                for _ in range(2):
                    result = evaluate(child.ws, reviewed, patch=raw, fingerprint=fingerprint)
                    commands += len(result["commands"])
                    if result["error"] or result["passed"] != child.ws.target:
                        raise ValueError("reviewed program failed the extended task")
                    seq = child.measure(reviewed, fingerprint, result)
                    checks.append({"evidence": seq, "record_digest": digest(result)})
                approved = {
                    "reviewed": {
                        "path": str(dest / "reviewed.patch"),
                        "tree": digest(reviewed),
                        "patch_sha256": digest(raw),
                        "commands": commands,
                        "measurements": checks,
                        "fingerprint": fingerprint,
                    }
                }
            child.ws.require_fingerprint(fingerprint)
            key = child.ws.key
        current()
        dest.mkdir(mode=0o700)
        (dest / ".gitignore").write_text("*\n")
        # The database is visible to the CLI only after the private copy
        # has completed, even when the destination is on another volume.
        pending = dest / ".pending"
        pending.touch(mode=0o600, exist_ok=False)
        shutil.copyfile(staging / "mosaic.sqlite3", pending)
        if reviewed is not None:
            with (dest / "reviewed.patch").open("xb") as output:
                output.write(raw)
        pending.rename(dest / "mosaic.sqlite3")
    return {
        "state": str(dest),
        "task": key,
        "source": parent,
        "inherited_rejections": exported,
        **approved,
        **({"gate_projection": digest(proof)} if proof is not None else {}),
    }
