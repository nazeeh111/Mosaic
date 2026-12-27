"""Produce a source-free audit record of the two post-selection investigations."""

import argparse
from pathlib import Path

from .evidence import gate, read, require, save, sha


def record(state):
    files = list(state.glob("results/*/report.json"))
    require(len(files) == 1, "expected one completed search")
    path = files[0]
    data = read(path)
    require(sha(data)[:20] == path.parent.name, "report changed")
    name = "solution.patch" if data["winner"] is not None else "witness.patch"
    require(sha(path.with_name(name).read_bytes()) == data["patch_sha256"], "patch changed")
    observed = [r for r in data["trace"] if r["tree"] == data["tree"]]
    require(
        len(observed) == 1
        and all(
            c["passed"] == observed[0]["passed"] and not c["cached"] for c in data["confirmations"]
        ),
        "confirmation changed",
    )
    return {
        "id": sha(data),
        "inputs": {r["run"]: r["tree"] for r in data["snapshots"]},
        **{
            key: data.get(key)
            for key in (
                "tree",
                "patch_sha256",
                "status",
                "new_over_failed_pool",
                "cross_run_required",
                "names",
                "donors",
                "budget",
                "attempts",
                "first_hit",
                "single_deletion_minimal",
                "wall_seconds",
                "residual",
            )
        },
        "commands": data["cost"]["test_processes"],
        "trace": [
            {
                "tree": r["tree"],
                "role": r["role"],
                "bits": r["passed"],
                "arm": r["decision"].get("arm"),
                "seconds": r["duration"],
            }
            for r in data["trace"]
        ],
    }


def forms(state, receipt, modules):
    proposal = record(state / "task")
    require(proposal["id"] == receipt["report"], "wrong acceptance receipt")
    require(
        set(proposal["inputs"].values()) == {r["tree"] for r in receipt["inputs"]}, "pool mismatch"
    )
    require(
        receipt["base"]["passed"] is False
        and all(r["passed"] is False for r in receipt["inputs"])
        and all(r["passed"] and r["tree"] == proposal["tree"] for r in receipt["confirmations"]),
        "acceptance mismatch",
    )
    require(receipt["new_over_failed_pool"] and proposal["cross_run_required"], "provenance")
    clean = []
    for module in modules:
        results = read(state / module)
        require(
            results["proposal"]["tree"] == proposal["tree"]
            and results["proposal"]["patch"] == proposal["patch_sha256"],
            "wrong audited tree",
        )
        for value in results.values():
            value.pop("examples")
        clean.append(results)
    return {"search": proposal, "gate": receipt, "upstream": clean}


def summarize(args):
    review = read(args.decimal / "review.json")
    first = record(args.decimal / "first")
    second = record(args.decimal / "revision")
    require(
        first["id"] == review["original"] and second["id"] == review["revised"],
        "decimal search drift",
    )
    signed = record(args.signed / "ledger")
    other = read(args.fields / "grade.json")
    before = forms(args.fields, other["receipt"], ["full-module.json"])
    after = forms(
        args.uploads,
        read(args.uploads / "receipt.json"),
        ["full-module-0.json", "full-module-1.json"],
    )
    require(before["search"]["tree"] in after["search"]["inputs"].values(), "first repair absent")
    require(second["tree"] in signed["inputs"].values(), "missing signed-zero counterexample")
    save(
        args.out / "followups.json",
        {
            "11206": {
                "original": first,
                "rejection": gate(review["rejection"]),
                "revised": second,
                "upstream": [gate(c) for c in review["checks"]],
                "differential": review["differential"],
                "signed": signed,
            },
            "14631": {
                "first": before,
                "initial_checks": [gate(c) for c in other["upstream"]],
                "revised": after,
            },
        },
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for name in ("decimal", "signed", "fields", "uploads"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--out", type=Path, default=Path("work/report"))
    summarize(parser.parse_args())
