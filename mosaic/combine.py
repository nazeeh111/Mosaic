"""Synthesize a pure Python function over measured failed implementations."""

from __future__ import annotations

import ast
import os
import tempfile
import time
from pathlib import Path

from . import challenge, lattice
from .audit import validated
from .challenge_inputs import key
from .control import resume_point
from .execution import evaluate
from .labels import checked_calls, examples, parts
from .workspace import canonical, digest, path_ok, read_tree

LIMIT = 32


def implementation(text, name):
    """Keep all other module bytes and the public signature fixed."""
    if not text or "_mosaic_" in text:
        raise ValueError("unsupported source or reserved _mosaic_ name")
    try:
        module = ast.parse(text)
    except (SyntaxError, RecursionError) as e:
        raise ValueError("cannot parse the function") from e
    defs = [f for f in module.body if isinstance(f, ast.FunctionDef) and f.name == name]
    if len(defs) != 1:
        raise ValueError("expected a unique top-level function")
    fn = defs[0]
    args = fn.args
    body = fn.body[1:] if ast.get_docstring(fn) is not None else fn.body
    if (
        not body
        or fn.decorator_list
        or args.vararg
        or args.kwarg
        or args.kwonlyargs
        or getattr(fn, "type_params", ())
        or body[0].lineno == fn.lineno
        or fn.end_lineno - fn.lineno > 128
    ):
        raise ValueError("use a short, undecorated synchronous function with positional arguments")
    for node in ast.walk(ast.Module(body=body, type_ignores=[])):
        if isinstance(
            node,
            (
                ast.Global,
                ast.Nonlocal,
                ast.Yield,
                ast.YieldFrom,
                ast.FunctionDef,
                ast.ClassDef,
                ast.AsyncFunctionDef,
            ),
        ) or (isinstance(node, ast.Name) and node.id == name):
            raise ValueError("use nonrecursive functions without nested definitions")
    lines = text.split("\n")
    first = body[0].lineno - 1
    indent = lines[first][: body[0].col_offset]
    if not indent or not indent.isspace():
        raise ValueError("unsupported function indentation")
    prefix = "\n".join(lines[:first]) + "\n"
    suffix = "\n".join(lines[fn.end_lineno :])
    params = tuple(a.arg for a in [*args.posonlyargs, *args.args])
    return (prefix, suffix, indent, params), ast.unparse(ast.Module(body=body, type_ignores=[]))


def assemble(signature, bodies, formula, kind=None):
    """Call each contributing body once, even if it occurs in several clauses."""
    prefix, suffix, indent, params = signature
    args = ", ".join(params)
    imports = ["min", "max"]
    if kind:
        imports.extend([kind, "zip"])
    lines = ["from builtins import " + ", ".join(f"{n} as _mosaic_{n}" for n in imports), ""]
    used = [i for i in range(len(bodies)) if formula.support >> i & 1]
    for i in used:
        lines.append(f"def _mosaic_run_{i}({args}):")
        # Parse and unparse an isolated body so strings containing newlines
        # are quoted before reindentation.
        lines.extend(indent + x for x in bodies[i].split("\n"))
        lines.append("")
    for i in used:
        lines.append(f"_mosaic_{i} = _mosaic_run_{i}({args})")

    def op(name, values):
        return values[0] if len(values) == 1 else f"_mosaic_{name}(" + ", ".join(values) + ")"

    top, inside = ("max", "min") if formula.lower else ("min", "max")
    values = {i: f"_mosaic_row[{j}]" if kind else f"_mosaic_{i}" for j, i in enumerate(used)}
    terms = [op(inside, [values[i] for i in used if t >> i & 1]) for t in formula.terms]
    expr = op(top, terms)
    if kind:
        items = ", ".join(f"_mosaic_{i}" for i in used)
        expr = f"_mosaic_{kind}({expr} for _mosaic_row in _mosaic_zip({items}, strict=True))"
    lines.append("return " + expr)
    nl = "\r\n" if prefix.endswith("\r\n") else "\n"
    text = prefix + "".join((indent + s if s else "") + nl for s in lines) + suffix
    ast.parse(text)
    return text


def frame(ws, call):
    path, _, name = call.rpartition(":")
    if (
        not path_ok(path)
        or path not in ws.base
        or not path.endswith(".py")
        or not name.isidentifier()
    ):
        raise ValueError("choose an editable path.py:function")
    signature, _ = implementation(ws.base[path], name)

    def body(tree):
        if not ws.admissible(tree) or {**tree, path: ws.base[path]} != ws.base:
            raise ValueError("only the named function may differ")
        got, code = implementation(tree[path], name)
        if got != signature:
            raise ValueError("function signature, indentation or surrounding code differs")
        return code

    return path, name, signature, body


def eligible(ws, report, space):
    seen = set()
    for row in report["trace"]:
        oid = row["tree"]
        if (
            oid in seen
            or row["role"] == "base"
            or row["passed"] in (None, ws.target)
            or row.get("unknown")
            or not space.valid(row["mask"])
        ):
            continue
        seen.add(oid)
        yield oid


def labels(targets, values):
    """Retain comparisons. Avoid putting actual implementation outputs in a task."""
    flat = []
    for target, value in zip(targets, values, strict=True):
        kind, want = parts(target)
        tag, items = parts(value)
        if kind != tag or len(items) != len(want):
            raise ValueError("output shape changed")
        for expected, actual in zip(want, items, strict=True):
            lattice.ordered([expected, actual])
            flat.append((actual, expected))
    weak = sum((v >= t) << i for i, (v, t) in enumerate(flat))
    strict = sum((v > t) << i for i, (v, t) in enumerate(flat))
    return [weak, strict]


def scope(report, call, cases, programs, simplify=None):
    values = [report, call, cases, programs]
    if simplify:
        values.append(simplify)
    return digest(values)


def steps(ws, signature, path, programs, bodies, cases, extra, check, simplify=None):
    """Live and offline runs use the same planner with different measurement functions."""
    kind = parts(cases[0]["expected"])[0]
    if simplify:
        if any(len(c["args"]) != len(signature[3]) for c in cases):
            raise ValueError("give every argument explicitly when simplifying")
        values = [x for c in cases for x in c["args"]]
        if simplify not in ("integers", "nonnegative") or any(
            type(x) is not int or (simplify == "nonnegative" and x < 0) for x in values
        ):
            raise ValueError("labeled arguments outside the selected integer domain")
    widths = [len(parts(c["expected"])[1]) for c in cases]
    columns = [p["signs"] for p in programs]
    model = lattice.fit_signs(columns, widths)
    result = {"example_count": len(cases), "widths": widths, "kind": kind or "scalar"}
    if isinstance(model, lattice.Conflict):
        cells = [[i, j] for i, width in enumerate(widths) for j in range(width)]
        goal = model.contribution
        result.update(
            witness=[model.at_least, model.at_most],
            witness_cells=[cells[model.at_least], cells[model.at_most]],
            requirements={str(i): op for i, op in goal.requirements().items()},
        )
        if extra:
            weak, strict = extra["signs"]
            model = lattice.fit_signs([*columns, extra["signs"]], widths)
            missing = (goal.lower & ~weak) | (goal.upper & strict)
            if bool(missing) != isinstance(model, lattice.Conflict):
                raise ValueError("contradictory extension")
            result["contribution"] = {
                **extra,
                "misses": [i for i in range(sum(widths)) if missing >> i & 1],
                "met": not missing,
            }
            programs = [*programs, extra]
        if isinstance(model, lattice.Conflict):
            return {**result, "status": "missing"}, None
    elif extra:
        raise ValueError("no missing contribution to check")

    compact, proved = model.compact()
    result.update(
        status="rejected",
        trials=[],
        minimum_workers=compact.lower.support.bit_count() if proved else None,
    )
    formulas = dict.fromkeys([compact.lower, compact.upper, model.lower, model.upper])
    tried = set()
    for formula in sorted(formulas, key=lambda f: f.cost()):
        if formula.support.bit_count() == 1:
            oid = programs[formula.support.bit_length() - 1]["tree"]
            if not extra or extra["tree"] != oid:
                continue
            proposals = [(extra["source"], None)]
        else:
            proposals = [(assemble(signature, bodies, formula, kind), None)]
            if simplify:
                from .linear import shorten

                prefix, suffix, indentation, params = signature
                if short := shorten(params, bodies, formula, kind, simplify):
                    lines, certificate = short
                    nl = "\r\n" if prefix.endswith("\r\n") else "\n"
                    text = prefix + "".join(indentation + s + nl for s in lines) + suffix
                    if len(text) < len(proposals[0][0]):
                        proposals.insert(0, (text, certificate))
        for text, certificate in proposals:
            tree = {**ws.base, path: text}
            oid = digest(tree)
            if oid in tried:
                continue
            tried.add(oid)
            patch = ws.patch(tree)
            verdict, proof = check(tree, patch)
            trial = {
                "tree": oid,
                "terms": [
                    [programs[i]["tree"] for i in range(len(programs)) if m >> i & 1]
                    for m in formula.terms
                ],
                "lower": formula.lower,
                **proof,
            }
            if certificate:
                trial["equivalence"] = certificate
            result["trials"].append(trial)
            if verdict:
                return {**result, "status": "passed", "patch_sha256": digest(patch)}, patch
    return result, None


def command(state, folder, report):
    return [
        "mosaic",
        "--state",
        str(state),
        "combine",
        report["call"],
        str(folder / "examples.json"),
        *(["--simplify", report["simplify"]] if "simplify" in report else []),
        "--request",
        report["scope"],
        "--worktree",
        ".",
    ]


def store_result(state, report, cases, patch, extra):
    folder = state / "combinations" / digest(report)[:20]
    outputs = {
        "report.json": (canonical(report) + "\n").encode(),
        "examples.json": (key(cases) + "\n").encode(),
    }
    if extra:
        outputs["contribution.py"] = extra["source"].encode()
    if patch is not None:
        outputs["solution.patch"] = patch
    if report["status"] == "missing":
        task = {
            k: report[k]
            for k in ("call", "witness_cells", "requirements", "scope", "widths", "kind")
        }
        task["examples"] = cases
        task["check"] = command(state, folder, report)
        outputs["next.json"] = (canonical(task) + "\n").encode()
    return save_files(folder, outputs)


def save_files(folder, outputs):
    parent = folder.parent
    parent.mkdir(exist_ok=True)
    if parent.is_symlink():
        raise ValueError("combination directory is a symlink")
    if not folder.exists():
        with tempfile.TemporaryDirectory(dir=parent) as temp:
            for name, data in outputs.items():
                (Path(temp) / name).write_bytes(data)
            os.rename(temp, folder)
    if folder.is_symlink() or any(
        (folder / k).is_symlink() or (folder / k).read_bytes() != v for k, v in outputs.items()
    ):
        raise ValueError("combined result changed")
    return folder


def combine(ledger, call, source, *, worktree=None, request=None, simplify=None):
    start = time.monotonic()
    ws = ledger.ws
    path, name, signature, body = frame(ws, call)
    cases = examples(source) if source else checked_calls(ws, path, name)
    inputs = [c["args"] for c in cases]
    targets = [c["expected"] for c in cases]
    latest = ledger.latest()
    if not latest:
        raise ValueError("first run recovery")
    root = ledger.state / "results" / latest
    _, report, space, task = validated(ledger, root / "report.json")
    if not task or report["status"] not in ("budget", "exhausted", "no_proposal", "time_limit"):
        raise ValueError("combine requires a stable unsuccessful recovery")
    charges = {}
    resume_point(ledger, root / "next.json", charges=charges)
    fp = report["fingerprint"]
    code = digest(challenge.PROBE.read_bytes())
    cost = {"processes": 0, "calls": 0, "recovery_model_calls": 0, **charges}
    programs = []
    bodies = []
    ignored = []

    def observe(tree):
        v = challenge.Version(ws, tree, digest(tree), fp)
        first = challenge.run(v, call, inputs, cost, code)
        again = challenge.run(v, call, inputs[::-1], cost, code)
        if digest(first) != digest(again[::-1]):
            raise ValueError("outputs changed between repetitions")
        return [r.get("returns") if r else None for r in first]

    def measure(tree):
        values = observe(tree)
        return {"tree": digest(tree), "outcomes": digest(values), "signs": labels(targets, values)}

    def check(tree, patch):
        answers = observe(tree)
        comparison = {
            "examples_passed": digest(answers) == digest(targets),
            "answers": digest(answers),
            "runs": [],
        }
        if not comparison["examples_passed"]:
            return False, comparison
        for _ in range(2):
            rec = evaluate(ws, tree, patch=patch, fingerprint=fp)
            seq = ledger.measure(tree, fp, rec)
            if rec["error"] or ledger.contradiction(digest(tree), fp, rec["passed"]):
                raise ValueError("inconclusive combined program")
            cost["test_processes"] += len(rec["commands"])
            cost["test_wall_seconds"] += rec["elapsed"]
            comparison["runs"].append({"evidence": seq, "record_digest": digest(rec)})
        return ws.admissible(tree) and rec["passed"] == ws.target, comparison

    for oid in eligible(ws, report, space):
        if len(programs) >= LIMIT:
            ignored.append(oid)
            continue
        tree = ledger.tree(oid)
        try:
            current = body(tree)
        except ValueError:
            ignored.append(oid)
            continue
        values = observe(tree)
        try:
            signs = labels(targets, values)
        except ValueError:
            ignored.append(oid)
            continue
        programs.append({"tree": oid, "outcomes": digest(values), "signs": signs})
        bodies.append(current)
    if not programs:
        raise ValueError(
            "no complete, compatible worker. Inspect the path, signature and example types"
        )
    stamp = scope(latest, call, cases, programs, simplify)
    if request is not None and request != stamp:
        raise ValueError("the request or the measured outputs changed, recompute first")
    extra = None
    if worktree:
        uploaded = read_tree(worktree, ws.base)
        bodies.append(body(uploaded))
        extra = {**measure(uploaded), "source": uploaded[path]}
    result, patch = steps(ws, signature, path, programs, bodies, cases, extra, check, simplify)
    if extra:
        result["contribution"].pop("source")
    ws.require_fingerprint(fp)
    history = [{k: v for k, v in s.items() if k != "mask"} for s in report["snapshots"]]
    if not ledger.current(latest, history) or extra and read_tree(worktree, ws.base) != uploaded:
        raise ValueError("inputs changed during combination")
    cost["total_processes"] = cost["processes"] + cost["test_processes"]
    cost["seconds"] = time.monotonic() - start
    evidence = {
        **result,
        "version": 1,
        "report": latest,
        "call": call,
        "scope": stamp,
        "programs": programs,
        "excluded": ignored,
        "from_tests": not source,
        "cost": cost,
    }
    if simplify:
        evidence["simplify"] = simplify
    folder = store_result(ledger.state, evidence, cases, patch, extra)
    answer = {**evidence, "receipt": str(folder / "report.json")}
    if patch is not None:
        answer["patch"] = str(folder / "solution.patch")
    if result["status"] == "missing":
        answer.update(check=command(ledger.state, folder, evidence), next=str(folder / "next.json"))
    return answer


def describe(result):
    from shlex import join

    lines = [
        f"{result['call']} · {result['example_count']} calls · {len(result['programs'])} measured versions"
    ]
    if result.get("excluded"):
        lines.append(f"Excluded {len(result['excluded'])} other versions from this calculation.")
    if "patch" in result:
        lines.append("The patch passed the examples and the original checks twice.")
        if proof := result["trials"][-1].get("equivalence"):
            domain = "nonnegative integers" if proof["domain"] == "nonnegative" else "integers"
            lines.append(
                f"The shorter formula agrees with the combination for arguments that are {domain}."
            )
        elif result.get("simplify"):
            lines.append("No verified simplification was used.")
        lines.append(join(["git", "apply", "--stat", result["patch"]]))
    elif result["status"] == "missing":
        rows = sorted({i + 1 for i, _ in result["witness_cells"]})
        lines.append(
            "No min/max combination fits example"
            + ("s " if len(rows) > 1 else " ")
            + " and ".join(map(str, rows))
            + "."
        )
        lines.append("Read the requirements for one more implementation in " + result["next"])
        lines.append("To test it from the working directory, run")
        lines.append(join(result["check"]))
    else:
        lines.append("No tested combination passed the complete contract.")
    lines.append("Evidence saved in " + result["receipt"])
    return "\n".join(lines)
