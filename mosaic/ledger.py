"""Durable local evidence. Small transactions survive interrupted searches."""

from __future__ import annotations

import json
import math
import sqlite3
import time
from pathlib import Path

from .excerpts import identity, project
from .workspace import Workspace, canonical, digest, git, resolve, validate_tree

_SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE trees (id TEXT PRIMARY KEY, body TEXT NOT NULL);
CREATE TABLE runs (name TEXT PRIMARY KEY, start REAL NOT NULL, finish REAL,
                  outcome TEXT, usd REAL, agent TEXT NOT NULL);
CREATE TABLE snapshots (seq INTEGER PRIMARY KEY, run TEXT NOT NULL, label TEXT NOT NULL,
                        tree TEXT NOT NULL, at REAL NOT NULL,
                        UNIQUE(run,label,tree));
CREATE TABLE evidence (seq INTEGER PRIMARY KEY, tree TEXT NOT NULL,
                       fingerprint TEXT NOT NULL, at REAL NOT NULL, record TEXT NOT NULL);
CREATE INDEX by_tree ON evidence(tree,fingerprint);
"""


class Ledger:
    def __init__(self, state, repo=None, spec=None, revision="HEAD"):
        self._scopes = {}
        self.state = Path(state).resolve()
        path = self.state / "mosaic.sqlite3"
        if spec is not None:
            if path.exists():
                raise ValueError("task already initialized")
            root = Path(git(Path(repo).resolve(), "rev-parse", "--show-toplevel").decode().strip())
            meta = {
                "repo": str(root),
                "spec": spec,
                "revision": resolve(root, revision),
                "version": 1,
            }
            self.ws = Workspace(root, self.state, meta["revision"], spec)
            path.touch(mode=0o600, exist_ok=False)
            ignore = self.state / ".gitignore"
            if self.state.name == ".mosaic" and not ignore.exists():
                with ignore.open("x") as f:
                    f.write("*\n")
            self.db = sqlite3.connect(path, timeout=30)
            with self.db:
                self.db.executescript(_SCHEMA)
                self.db.execute("INSERT INTO meta VALUES ('config',?)", (canonical(meta),))
        else:
            if not path.is_file():
                raise ValueError("no task here, run mosaic init first")
            self.db = sqlite3.connect(path, timeout=30)
            meta = json.loads(
                self.db.execute("SELECT value FROM meta WHERE key='config'").fetchone()[0]
            )
            if meta["version"] != 1:
                raise ValueError("unsupported ledger version")
            self.ws = Workspace(Path(meta["repo"]), self.state, meta["revision"], meta["spec"])

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.db.close()

    def _put(self, tree, paths=None, fragment=None):
        validate_tree(tree, self.ws.base if paths is None else paths)
        oid = identity(tree, fragment)
        self.db.execute("INSERT OR IGNORE INTO trees VALUES(?,?)", (oid, canonical(tree)))
        return oid

    def tree(self, oid, paths=None, fragment=None):
        row = self.db.execute("SELECT body FROM trees WHERE id=?", (oid,)).fetchone()
        if not row or identity(json.loads(row[0]), fragment) != oid:
            raise ValueError("unknown or corrupted snapshot")
        return validate_tree(json.loads(row[0]), self.ws.base if paths is None else paths)

    def _insert(self, run, label, tree, fragment=None, *, seq=None, at=None):
        """Store a whole snapshot or just the observed files, in the caller's transaction."""
        paths = None
        if fragment is not None:
            excerpt = isinstance(fragment, dict) and "lines" in fragment
            if (
                not isinstance(fragment, dict)
                or set(fragment)
                != ({"paths", "archive", "lines"} if excerpt else {"paths", "archive", "patch"})
                or not isinstance(tree, dict)
                or not tree
                or not tree.keys() <= self.ws.base.keys()
                or fragment["paths"] != sorted(tree)
                or (
                    not excerpt
                    and (
                        tree.keys() == self.ws.base.keys()
                        or any(tree[p] == self.ws.base[p] for p in tree)
                    )
                )
                or label == "terminal"
                or any(
                    not isinstance(v, str) or len(v) != 64 or set(v) - set("0123456789abcdef")
                    for v in (fragment.get("patch", fragment["archive"]), fragment["archive"])
                )
            ):
                raise ValueError("invalid partial observation")
            if excerpt:
                project(self.ws.base, tree, fragment)
            paths = fragment["paths"]
        oid = self._put(tree, paths, fragment)
        row = self.db.execute(
            "INSERT OR IGNORE INTO snapshots VALUES (?,?,?,?,?)",
            (seq, run, label, oid, time.time() if at is None else at),
        )
        if row.rowcount and fragment is not None:
            self.db.execute(
                "INSERT INTO meta VALUES (?,?)",
                (f"fragment:{row.lastrowid}", canonical(fragment)),
            )
        return oid

    def record(self, run, label, tree, *, fragment=None):
        return self.record_many([(run, label, tree, fragment)])[0]

    def record_many(self, snapshots):
        """Add reviewed snapshots atomically with the same run checks as record()."""
        ids = []
        with self.db:
            for run, label, tree, fragment in snapshots:
                if (
                    not isinstance(run, str)
                    or not run.strip()
                    or not isinstance(label, str)
                    or not label.strip()
                ):
                    raise ValueError("nonempty run and label required")
                if self.db.execute(
                    "SELECT 1 FROM runs WHERE name=? AND finish IS NOT NULL", (run,)
                ).fetchone():
                    raise ValueError("completed run is closed to further snapshots")
                ids.append(self._insert(run, label, tree, fragment=fragment))
        return ids

    def snapshots(self):
        return [
            {
                "seq": seq,
                "run": run,
                "label": label,
                "tree": oid,
                "at": at,
                **({"fragment": json.loads(info)} if info is not None else {}),
            }
            for seq, run, label, oid, at, info in self.db.execute(
                "SELECT s.*, m.value FROM snapshots s LEFT JOIN meta m "
                "ON m.key='fragment:' || s.seq ORDER BY s.seq"
            )
        ]

    def observation(self, snap):
        return self.tree(snap["tree"], snap.get("fragment", {}).get("paths"), snap.get("fragment"))

    def start_run(self, name, agent, usd):
        if not name.strip() or (usd is not None and (not math.isfinite(usd) or usd < 0)):
            raise ValueError("invalid run name or cost")
        with self.db:
            if self.db.execute("SELECT 1 FROM snapshots WHERE run=?", (name,)).fetchone():
                raise ValueError("run name already recorded")
            try:
                self.db.execute(
                    "INSERT INTO runs(name,start,agent,usd) VALUES(?,?,?,?)",
                    (name, time.time(), agent, usd),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError(
                    "run already started, inspect it before choosing a new ID"
                ) from exc

    def finish_run(self, name, result):
        with self.db:
            self.db.execute(
                "UPDATE runs SET outcome=?,finish=? WHERE name=?",
                (canonical(result), time.time(), name),
            )

    def runs(self):
        return [
            {
                "run": name,
                "agent": agent,
                "start": start,
                "finish": end,
                "usd": usd,
                "outcome": json.loads(outcome) if outcome else None,
            }
            for name, start, end, outcome, usd, agent in self.db.execute(
                "SELECT * FROM runs ORDER BY start"
            )
        ]

    def measure(self, tree, fingerprint, record):
        with self.db:
            oid = self._put(tree)
            cur = self.db.execute(
                "INSERT INTO evidence(tree,fingerprint,at,record) VALUES (?,?,?,?)",
                (oid, fingerprint, time.time(), canonical(record)),
            )
        return cur.lastrowid

    def previous(self, oid, fingerprint):
        row = self.db.execute(
            "SELECT seq,record FROM evidence WHERE tree=? AND fingerprint=? ORDER BY seq DESC LIMIT 1",
            (oid, fingerprint),
        ).fetchone()
        if not row:
            return None
        record = json.loads(row[1])
        if "inherited" in record or "extends" in record or "shared" in record:
            self.evidence(oid, fingerprint, {"evidence": row[0], "record_digest": digest(record)})
        return row[0], record

    def _scope_conflict(self, oid, fingerprint):
        """Index opposite answers by the bytes the command could actually see.

        Include other complete programs and earlier recoveries. A later
        independent verification can contradict a live handoff too.
        """
        scopes = self.ws.spec["isolate"]
        last, index = self._scopes.get(fingerprint, (0, {}))
        for seq, key, raw in self.db.execute(
            "SELECT seq,tree,record FROM evidence WHERE seq>? AND fingerprint=? ORDER BY seq",
            (last, fingerprint),
        ):
            last = seq
            rec = json.loads(raw)
            if rec["passed"] is None:
                continue
            tree = self.tree(key)
            source = {"evidence": seq, "tree": key, "record_digest": digest(rec)}
            for name in scopes.keys() & rec["checks"].keys():
                identity = name, digest({p: tree[p] for p in scopes[name]})
                index.setdefault(identity, {}).setdefault(rec["checks"][name], source)
        self._scopes[fingerprint] = last, index
        tree = self.tree(oid)
        for name, paths in sorted(scopes.items()):
            pair = index.get((name, digest({p: tree[p] for p in paths})), {})
            if True in pair and False in pair:
                return {"scope": name, **pair[False], "against": pair[True]}
        return None

    def contradiction(self, oid, fingerprint, passed, unknown=0):
        """Find opposing measurements even when this row deferred their check."""
        if passed is None:
            return None
        if self.ws.spec.get("isolate") and (conflict := self._scope_conflict(oid, fingerprint)):
            return conflict
        known, pending = passed, unknown
        sources = []
        for seq, data in self.db.execute(
            "SELECT seq,record FROM evidence WHERE tree=? AND fingerprint=? ORDER BY seq",
            (oid, fingerprint),
        ):
            other = json.loads(data)
            if other["passed"] is None:
                continue
            skipped = other.get("unknown", 0)
            disagreement = (other["passed"] ^ known) & ~(pending | skipped)
            if disagreement:
                ref = {"evidence": seq, "record_digest": digest(other)}
                if not disagreement & ~unknown:
                    # The current row cannot testify to this difference.
                    # Cite both records that actually measured the check.
                    ref["against"] = next(r for mask, r in sources if mask & disagreement)
                return ref
            if added := pending & ~skipped:
                sources.append((added, {"evidence": seq, "record_digest": digest(other)}))
                known |= added & other["passed"]
                pending &= ~added
        return None

    def observed_success(self, fingerprint):
        """Locate an admissible pass even if a cheaper retry missed it."""
        observations = self.db.execute(
            "SELECT tree,record FROM evidence WHERE fingerprint=? ORDER BY seq DESC", (fingerprint,)
        )
        for oid, raw in observations:
            event = json.loads(raw)
            if (
                event["passed"] == self.ws.target
                and not event.get("unknown")
                and self.ws.admissible(self.tree(oid))
            ):
                return oid
        return None

    def disputed(self, report):
        """Check all observations supporting a live diagnosis, including non-witnesses."""
        fingerprint = report["fingerprint"]
        if any(
            self.contradiction(r["tree"], fingerprint, r["passed"], r.get("unknown", 0))
            for r in report["trace"]
        ):
            return True
        # An independent verification can find a better witness or disprove the
        # claimed conflict without changing any existing snapshot.
        residual = report["residual"]
        best = len(residual["preserve"])
        core = sum(1 << i for i, n in enumerate(self.ws.names) if n in residual["incompatible"])
        last = max(r["evidence"] for r in report["confirmations"])
        for oid, raw in self.db.execute(
            "SELECT tree,record FROM evidence WHERE fingerprint=? AND seq>?", (fingerprint, last)
        ):
            passed = json.loads(raw)["passed"]
            if (
                passed is not None
                and (passed.bit_count() > best or passed & core == core)
                and self.ws.admissible(self.tree(oid))
            ):
                return True
        return False

    def publish(self, report_id, *, recovered_under=None):
        # A later budget miss supersedes a live handoff. It must not
        # erase the last confirmed reconstruction in this environment.
        pointers = [("latest", report_id)]
        if recovered_under is not None:
            pointers.append(("recovered:" + recovered_under, report_id))
        with self.db:
            self.db.executemany("INSERT OR REPLACE INTO meta VALUES (?,?)", pointers)

    def latest(self, *, recovered_under=None):
        key = "latest" if recovered_under is None else "recovered:" + recovered_under
        row = self.db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return row[0] if row else None

    def current(self, report_id, snapshots):
        return self.latest() == report_id and snapshots == self.snapshots()

    def report(self, key):
        if len(key) != 20 or not set(key) <= set("0123456789abcdef"):
            raise ValueError("invalid local report ID")
        result = json.loads((self.state / "results" / key / "report.json").read_bytes())
        if digest(result)[:20] != key or result["task"] != self.ws.key:
            raise ValueError("corrupted prior report")
        return result

    def _record(self, oid, fingerprint, event):
        row = self.db.execute(
            "SELECT record FROM evidence WHERE seq=? AND tree=? AND fingerprint=?",
            (event["evidence"], oid, fingerprint),
        ).fetchone()
        if row is None:
            raise ValueError("missing evidence or different measurement identity")
        record = json.loads(row[0])
        if digest(record) != event["record_digest"]:
            raise ValueError("evidence mismatch: record bytes")
        return record

    def _check_shared(self, oid, fingerprint, seq, record):
        """A scoped result must cite an earlier real command on identical file bytes."""
        isolated = self.ws.spec.get("isolate", {})
        tree = self.tree(oid)
        executed = {c["check"] for c in record["commands"]}
        owners = {}
        for name, link in record["shared"].items():
            if (
                name not in isolated
                or name in executed
                or type(link["evidence"]) is not int
                or not 0 < link["evidence"] < seq
            ):
                raise ValueError("invalid scoped observation")
            origin = link["tree"], link["evidence"], link["record_digest"]
            if origin not in owners:
                owners[origin] = (
                    self.tree(link["tree"]),
                    self._record(link["tree"], fingerprint, link),
                )
            original, row = owners[origin]
            actual = [c for c in row["commands"] if c["check"] == name]
            value = record["checks"].get(name)
            if (
                len(actual) != 1
                or row["passed"] is None
                or name in row.get("shared", {})
                or type(value) is not bool
                or row["checks"].get(name) is not value
                or actual[0]["status"] != "exit"
                or type(actual[0]["exit"]) is not int
                or actual[0]["exit"] != int(not value)
                or any(tree[p] != original[p] for p in isolated[name])
                or actual[0].get("scope") != digest({p: tree[p] for p in isolated[name]})
            ):
                raise ValueError("scoped command evidence differs from its source")

    def evidence(self, oid, fingerprint, event):
        """Verify every link to the initial observation without a recursion limit."""
        latest = child = None
        while True:
            record = self._record(oid, fingerprint, event)
            if "shared" in record:
                self._check_shared(oid, fingerprint, event["evidence"], record)
            if "inherited" in record:
                from .extension import validate_inherited

                validate_inherited(self, oid, record)
            if child is None:
                latest = record
            else:
                self._check_extension(record, child)
            if "extends" not in record:
                return latest
            origin = record["extends"]
            if not 0 < origin["evidence"] < event["evidence"]:
                raise ValueError("invalid prior observation ID")
            child, event = record, origin

    def _check_extension(self, previous, record):
        missing = set(self.ws.names) - previous["checks"].keys()
        expected = {record["focus"]} if "focus" in record else missing
        executions = [c["check"] for c in record["commands"]]
        if (
            previous["passed"] is None
            or not previous.get("unknown")
            or not previous["checks"].items() <= record["checks"].items()
            or not expected <= missing <= set(self.ws.spec.get("defer", ()))
            or not executions
            or len(executions) != len(set(executions))
            or not set(executions) <= expected
            or (
                record["passed"] is not None
                and (
                    set(executions) != expected
                    or record["checks"].keys() - previous["checks"].keys() != expected
                    or any(
                        c["status"] != "exit"
                        or c["exit"] not in (0, 1)
                        or (c["exit"] == 0) != record["checks"][c["check"]]
                        for c in record["commands"]
                    )
                )
            )
        ):
            raise ValueError("evidence mismatch: incomplete extension")

    def export(self):
        snaps = self.snapshots()
        content = {
            "version": 3
            if any("lines" in s.get("fragment", {}) for s in snaps)
            else 2
            if any("fragment" in s for s in snaps)
            else 1,
            "task": self.ws.key,
            "base": self.ws.revision,
            "source": digest(self.ws.base),
            "snapshots": [
                {k: s[k] for k in ("run", "label", "tree", "fragment") if k in s} for s in snaps
            ],
            "trees": {s["tree"]: self.observation(s) for s in snaps},
        }
        return {"digest": digest(content), "content": content}

    def ingest(self, bundle, prefix, *, retest=False):
        # A peer sends data. Never import check commands, success claims,
        # billing records or executable instructions from another ledger.
        body = bundle["content"]
        if (
            bundle["digest"] != digest(body)
            or (
                body["task"] != self.ws.key
                and not (
                    retest
                    and body.get("base") == self.ws.revision
                    and body.get("source") == digest(self.ws.base)
                )
            )
            or body["version"] not in (1, 2, 3)
            or not prefix.strip()
        ):
            raise ValueError("damaged bundle, empty prefix, or wrong task")
        records = []
        for s in body["snapshots"]:
            if "fragment" in s and (
                body["version"] < 2
                or not isinstance(s["fragment"], dict)
                or ("lines" in s["fragment"] and body["version"] < 3)
            ):
                raise ValueError("invalid fragment bundle")
            tree = body["trees"][s["tree"]]
            if identity(tree, s.get("fragment")) != s["tree"] or not all(
                isinstance(s[k], str) and s[k].strip() for k in ("run", "label")
            ):
                raise ValueError("bad snapshot in bundle")
            records.append((prefix + "/" + s["run"], s["label"], tree, s.get("fragment")))
        with self.db:
            for run, label, tree, fragment in records:
                if self.db.execute("SELECT 1 FROM runs WHERE name=?", (run,)).fetchone():
                    raise ValueError("bundle would modify a worker run")
                self._insert(run, label, tree, fragment)
        return len(records)
