"""Repair a half-finished CSV migration with no passing example for any field."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIELDS = [
    "name",
    "account",
    "region",
    "item",
    "month",
    "amount",
    "units",
    "total",
    "order",
    "customer",
    "currency",
    "date",
]
CODE = """
def dump(record):
    return {outgoing[k]: v for k, v in record.items()}


def load(row):
    return {k: row[v] for k, v in incoming.items() if v in row}
"""


def source(changed=()):
    # Two unfinished conversions per field. Both sides must follow the
    # published schema, including when an unrelated field is absent.
    out = []
    for side, order in enumerate((FIELDS, sorted(FIELDS))):
        out.append(("incoming" if side else "outgoing") + " = {\n")
        for key in order:
            current = (FIELDS.index(key) % 3 == 1) ^ bool(side) ^ (key in changed)
            label = key.upper() if current else key.lower()
            out.append(f"    {key!r}: {label!r},\n")
        out.append("}\n\n")
    return "".join(out) + CODE


def fixture(repo):
    suite = "import unittest\nfrom invoice import dump, load\n\nclass Fields(unittest.TestCase):\n"
    for name in FIELDS:
        suite += f"""
    def test_{name}(self):
        item = {{{name!r}: 'one'}}
        wire = {{{name.upper()!r}: 'one'}}
        self.assertEqual((dump(item), load(wire)), (wire, item))
"""
    (repo / "tests").mkdir()
    (repo / "tests/test_csv.py").write_text(suite)
    (repo / "invoice.py").write_text(source())


def run(folder, installed):
    folder = folder.resolve()
    repo = folder / "invoices"
    repo.mkdir()
    command = ["mosaic"] if installed else [sys.executable, "-B", "-m", "mosaic"]

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=repo, timeout=60)

    fixture(repo)
    git("init", "-q")
    git("add", ".")
    git(
        "-c",
        "user.name=Demo",
        "-c",
        "user.email=demo@localhost",
        "-c",
        "commit.gpgSign=false",
        "commit",
        "-qm",
        "Partial CSV migration",
    )
    patches = []
    for i in range(2):
        # Each submitted batch swaps the two mistakes for a different
        # subset of fields. Neither fixes a round trip.
        (repo / "invoice.py").write_text(source(FIELDS[i::2]))
        path = folder / f"attempt-{i}.patch"
        path.write_bytes(git("diff", "--", "invoice.py"))
        patches.append(str(path))
    (repo / "invoice.py").write_text(source())
    print("Testing two failed patches and their combinations.", flush=True)
    proc = subprocess.run(
        [
            *command,
            "--state",
            str(folder / "ledger"),
            "rescue",
            "--repo",
            str(repo),
            "--json",
            *patches,
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=1800,
        check=False,
    )
    if proc.returncode:
        raise RuntimeError(proc.stderr or proc.stdout)
    answer = json.loads(proc.stdout)
    report = json.loads(Path(answer["report"]).read_text())
    assert answer["audited"] and answer["new_over_failed_pool"] and report["cross_run_required"]
    inputs = [r["passed"] for r in report["trace"] if r["role"] in ("base", "input")]
    assert inputs == [0, 0, 0] and len(report["edits"]) == 24
    assert len(report["confirmations"]) == 2 and report["first_hit"] <= 24
    assert not git("status", "--porcelain")
    git("apply", "--check", answer["patch"])
    git("apply", answer["patch"])
    # The broader check uses the standard CSV implementation, Unicode,
    # quoting and every subset of fields. It never participates in search.
    gate = f"""import csv, io, itertools
from invoice import dump, load
for fields in itertools.chain.from_iterable(itertools.combinations({FIELDS!r}, k) for k in range({len(FIELDS) + 1})):
    values = {{k:'α,"'+k+'"' for k in fields}}
    if not fields:
        assert dump(values) == load(values) == {{}}
        continue
    stream = io.StringIO()
    writer = csv.DictWriter(stream, [k.upper() for k in fields])
    writer.writeheader()
    writer.writerow(dump(values))
    stream.seek(0)
    row = next(csv.DictReader(stream))
    assert row == {{k.upper(): v for k,v in values.items()}}
    assert load(row) == values
"""
    for _ in range(2):
        subprocess.run([sys.executable, "-B", "-c", gate], cwd=repo, check=True, timeout=120)
    print(
        f"All {len(FIELDS)} checks failed on both inputs. First pass after {report['first_hit']} proposals."
    )
    print("Independent CSV check passed on all 4,096 field subsets twice.")
    print(
        f"Tests during recovery including reduction and confirmation: {answer['cost']['test_processes']}"
    )
    print("Report", answer["report"])
    return answer


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keep", type=Path, help="create a new directory and keep the example")
    parser.add_argument("--installed", action="store_true", help="run mosaic from PATH")
    args = parser.parse_args()
    if args.keep:
        args.keep.mkdir(parents=True)
        run(args.keep, args.installed)
    else:
        with tempfile.TemporaryDirectory() as folder:
            run(Path(folder), args.installed)
