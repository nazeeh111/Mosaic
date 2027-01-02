"""Expose disagreements as small, replayable calls. Only a reviewer can choose a behavior."""

from __future__ import annotations

import difflib
import json
import time
from dataclasses import dataclass
from itertools import chain, islice
from pathlib import Path

from . import challenge_inputs as inputs
from .edits import bits
from .execution import _unique, evaluate, execute
from .extension import extend
from .solutions import checked, live_source
from .workspace import Workspace, digest, git, path_ok, read_tree, resolve

PROBE = Path(__file__).with_name("challenge_probe.py").resolve()
TRACE = PROBE.with_name("challenge_trace.py")
RUN = ["{python}", "-I", "-B", str(PROBE)]


@dataclass
class Version:
    ws: Workspace
    tree: dict
    identity: str
    fingerprint: str


def revisions(refs, call=None, trace=False):
    repo = Path(git(Path.cwd(), "rev-parse", "--show-toplevel").decode().strip()).resolve()
    a, b = (resolve(repo, ref) for ref in refs)
    if a == b:
        raise ValueError("choose two different Git commits")
    if call and not trace:
        paths = [call.rpartition(":")[0]]
    else:
        diff = git(repo, "diff", "--name-only", "-z", "--no-renames", "--diff-filter=M", a, b, "--")
        paths = [p for p in diff.decode().split("\0") if p.endswith(".py") and path_ok(p)]
        src = [
            p
            for p in paths
            if not any(t.startswith("test") or t.endswith("_test.py") for t in p.split("/"))
        ]
        paths = src or paths
        if call and call.rpartition(":")[0] not in paths:
            paths.append(call.rpartition(":")[0])
    if not 1 <= len(paths) <= 64:
        raise ValueError("use --call path.py:name to compare a shared Python entry point")
    spec = {
        "version": 1,
        "goal": "Compare two revisions",
        "paths": paths,
        "checks": {"observe": RUN},
        "timeout": 120,
    }
    versions = []
    for commit in (a, b):
        ws = Workspace(repo, repo, commit, spec)
        versions.append(Version(ws, ws.base, commit, ws.fingerprint()))
    return versions


def entry(versions, call):
    """A public wrapper can remain unchanged when an internal dependency changes."""
    if not call:
        return inputs.identify([v.tree for v in versions], None)
    path = call.rpartition(":")[0]
    if not path_ok(path) or not path.endswith(".py"):
        raise ValueError("choose a shared top-level function with --call path.py:name")
    trees = []
    for v in versions:
        data = v.tree[path] if path in v.tree else v.ws.files.get(path, (None,))[0]
        trees.append({path: data})
    return inputs.identify(trees, call)


def changed(versions):
    """Old line numbers near edits. These only help prioritize call sites."""
    first, *others = versions
    for path, old in first.tree.items():
        if not old or not path.endswith(".py"):
            continue
        before = old.splitlines()
        lines = set()
        for version in others:
            if version.tree[path] == old:
                continue
            after = (version.tree[path] or "").splitlines()
            for action, a, b, _, _ in difflib.SequenceMatcher(None, before, after).get_opcodes():
                if action != "equal":
                    lines.update(range(max(1, a), min(len(before), b + 1) + 1))
        if lines:
            yield path, sorted(lines)[:256]


def observe_tests(versions, call, selectors, cost):
    from importlib.util import find_spec

    if not find_spec("pytest"):
        raise ValueError(
            "install mosaic-recovery[pytest] in the project environment to use --pytest"
        )
    v = versions[0]
    paths = []
    for selector in selectors:
        path = selector.partition("::")[0].removeprefix("./")
        if path != "." and (
            not path_ok(path) or not any(p == path or p.startswith(path + "/") for p in v.ws.files)
        ):
            raise ValueError("use --pytest with a tracked test path or node in the first version")
        paths.append("./" + selector.removeprefix("./"))
    request = inputs.key({"changed": dict(changed(versions)), "selectors": paths, "call": call})
    if len(request) > 96000:
        raise ValueError("pytest request is too large, narrow the comparison or the selectors")
    code = digest(TRACE.read_bytes())
    v.ws.require_fingerprint(v.fingerprint)
    with v.ws.checkout(v.tree) as root:
        result = execute(
            root,
            ["{python}", "-I", "-B", str(TRACE), request],
            v.ws.spec.get("timeout", 30),
            output_limit=3_000_000,
        )
        cost["processes"] += 1
        v.ws.require_fingerprint(v.fingerprint)
        if read_tree(root, v.tree) != v.tree or digest(TRACE.read_bytes()) != code:
            raise ValueError("pytest input or observer changed during collection")
        if result["status"] != "exit" or result["exit"] or result["truncated"]:
            raise ValueError(
                f"could not learn from pytest on {v.identity[:12]} ({result['status']}). "
                "Check the test selection and dependencies. Selected tests must pass"
            )
    summary = json.loads(result["stdout"], object_pairs_hook=_unique)
    calls = summary.pop("calls")
    forwarded = summary.pop("forwarded")
    cost["tests"] += sum(summary["phases"].values())
    for name, samples in calls.items():
        if call and name != call:
            continue
        try:
            _, functions = entry(versions, name)
        except ValueError:
            continue
        observed = [inputs.arguments(args) for args in samples]
        summary.update(examples=len(observed), version=v.identity, forwarded=forwarded[name])
        return name, functions, observed, summary
    raise ValueError(
        "no shared positional function observed by pytest. Try another --pytest path, "
        "or omit --pytest and supply --call and --seed"
    )


def neighbors(space, winner):
    """Try removing, adding or replacing a change using only the existing vocabulary."""
    # A repair may leave an entire submitted file untouched. Try that
    # observed change as one intervention before splitting its internals.
    intact = set()
    for group in space.paths.values():
        if group & winner or not group:
            continue
        for original in space.originals:
            if part := original & group:
                intact.add(winner | part)
    choices = set()
    for bit in space.items:
        variant = space.drop(winner, bit) if winner & bit else space.overlay(winner, bit)
        choices.add(variant)
        if variant & bit:
            choices.add(space.close(variant))
    for group in (intact, choices - intact):
        for mask in sorted(
            group - {0, winner}, key=lambda m: ((m ^ winner).bit_count(), m.bit_count(), m)
        ):
            if space.valid(mask) and space.parses(mask):
                yield mask


def explore(ledger, report, space, ids, limit, budget, cost, current):
    """Look for ambiguity, counting failed and inconclusive attempts against the limit."""
    ws = ledger.ws
    fingerprint = report["fingerprint"]
    seen = {r["tree"] for r in report["trace"]}
    attempts = []
    rivals = ()
    if report.get("preservation", {}).get("ties"):
        from .preservation import alternatives

        rivals = alternatives(ledger, report, space)
    for mask in chain(rivals, neighbors(space, report["winner"])):
        if len(attempts) >= budget or len(ids) >= limit:
            break
        tree = space.render(mask)
        key = digest(tree)
        if key in seen:
            continue
        seen.add(key)
        current()
        result = evaluate(ws, tree, fingerprint=fingerprint)
        cost["tests"] += len(result["commands"])
        event = ledger.measure(tree, fingerprint, result)
        status = "failed"
        if (
            result["error"]
            or result["passed"] is None
            or ledger.contradiction(key, fingerprint, result["passed"])
        ):
            status = "inconclusive"
        elif result["passed"] == ws.target:
            status = "passed"
            ids.append(key)
        changes = []
        for bit in bits(report["winner"] ^ mask):
            e = space.items[bit]
            line = (ws.base[e.path] or "").count("\n", 0, e.start) + 1
            changes.append(
                {
                    "path": e.path,
                    "line": line,
                    "edit": bit,
                    "action": "add" if mask & bit else "remove",
                }
            )
        attempts.append(
            {"tree": key, "mask": mask, "status": status, "evidence": event, "changes": changes}
        )
    return attempts


def reported(ledger, path, limit, budget=0, cost=None):
    ws = ledger.ws
    _, report, space, _ = checked(ledger, path)
    assembled = "assembly" in report
    if report["status"] not in ("selected", "recovered") or (
        not assembled and report["winner"] is None
    ):
        raise ValueError("challenge needs a stable passing solution")
    fingerprint = report["fingerprint"]
    pool = [{k: v for k, v in s.items() if k != "mask"} for s in report["snapshots"]]
    current_id = live_source(ledger, report)

    def current():
        if not ledger.current(current_id, pool):
            raise ValueError("superseded report or changed inputs, recover again")
        ws.require_fingerprint(fingerprint)
        if any(
            ledger.contradiction(r["tree"], fingerprint, r["passed"], r.get("unknown", 0))
            for r in report["trace"]
        ):
            raise ValueError("contradictory measurements, recover again")

    current()
    # A pre-reduction pass can expose a behavior the reduced patch lost.
    winner = report["tree"]
    ids = [winner]
    if assembled and budget:
        from .edits import Space

        # Explore removals from this generated patch. Its edits have no
        # mask in the preceding search, so create a local vocabulary here.
        space = Space(ws.base, [ledger.tree(winner)], ws.spec.get("requires"))
        report = {**report, "winner": space.originals[0]}
    if not assembled:
        for row in report["trace"]:
            if (
                row["passed"] == ws.target
                and not row.get("unknown")
                and space.valid(row["mask"])
                and row["tree"] not in ids
            ):
                ids.append(row["tree"])
    trials = explore(ledger, report, space, ids, limit, budget, cost, current) if budget else []
    basis = "passing_programs" if len(ids) > 1 else "change_from_failing_base"
    if len(ids) == 1:
        ids.append(digest(ws.base))
    versions = [Version(ws, ledger.tree(k), k, fingerprint) for k in ids[:limit]]
    return versions, basis, len(ids), current, trials


def command(call, cases, expect=None):
    path, name = call.rsplit(":", 1)
    payload = {"path": path, "name": name, "inputs": cases}
    if expect is not None:
        payload["expect"] = expect
    return [*RUN, inputs.key(payload)]


def check_programs(ledger, versions, basis, cost):
    for i, v in enumerate(versions):
        result = evaluate(v.ws, v.tree, fingerprint=v.fingerprint)
        cost["tests"] += len(result["commands"])
        ledger.measure(v.tree, v.fingerprint, result)
        should_pass = i == 0 or basis == "passing_programs"
        if (
            result["error"]
            or (result["passed"] == v.ws.target) != should_pass
            or ledger.contradiction(v.identity, v.fingerprint, result["passed"])
        ):
            raise ValueError("the public outcome changed or could not be rechecked, recover again")


def run(version, call, cases, cost, code):
    """A batch has one function instance. A selected call also runs by itself."""
    ws = version.ws

    def unchanged():
        ws.require_fingerprint(version.fingerprint)
        if digest(PROBE.read_bytes()) != code:
            raise ValueError("challenge runner changed")

    unchanged()
    with ws.checkout(version.tree) as root:
        result = execute(
            root, command(call, cases), ws.spec.get("timeout", 30), output_limit=2_000_000
        )
        cost["processes"] += 1
        cost["calls"] += len(cases)
        unchanged()
        if read_tree(root, ws.base) != version.tree:
            raise ValueError("observation changed an editable file")
        if result["status"] != "exit" or result["exit"] != 0 or result["truncated"]:
            raise ValueError(
                f"challenge could not observe {call} at {version.identity[:12]} ({result['status']}). Check imports, dependencies and timeout"
            )
        values = json.loads(result["stdout"], object_pairs_hook=_unique)
    if (
        not isinstance(values, list)
        or len(values) != len(cases)
        or not all(
            x is None or isinstance(x, dict) and set(x) in ({"returns"}, {"raises"}) for x in values
        )
    ):
        raise ValueError("missing or malformed observation")
    return values


def select(cases, rows, examples=()):
    """Choose a small split without letting equivalent submissions multiply votes."""
    usable = [i for i, values in enumerate(rows) if None not in values]
    profiles = {}
    known = set(map(inputs.key, examples))
    ordered = inputs.order_hints(examples)
    if not usable:
        return None
    for i in range(len(rows[0])):
        profiles.setdefault(tuple(inputs.key(rows[k][i]) for k in usable), i)
    scores = {}
    for k in usable:
        values = rows[k]
        groups = {}
        for col in profiles.values():
            outcome = inputs.key(values[col])
            groups[outcome] = groups.get(outcome, 0) + 1
        if len(groups) > 1:
            scores[k] = (
                inputs.key(cases[k]) not in known,
                not inputs.conforms(cases[k], ordered),
                any("raises" in v for v in values) + all("raises" in v for v in values),
                max(groups.values()),
                -len(groups),
                *inputs.complexity(cases[k]),
            )
    return min(scores, key=scores.get, default=None)


def compare(versions, call, functions, supplied, seeds, budget, cost, code, traced=False):
    sample = []
    feed = []
    seen = set()
    size = 0

    def take(candidates, limit):
        nonlocal size
        start = len(sample)
        for case in islice(candidates, 4096):
            if not inputs.simple(case) or (
                supplied is None and not all(inputs.allowed(f, case) for f in functions)
            ):
                continue
            if traced and not any(
                len(case) == len(s) and all(type(a) is type(b) for a, b in zip(case, s))
                for s in seeds
            ):
                continue
            encoding = inputs.key(case)
            if encoding in seen or len(encoding) > 4096 or size + len(encoding) > 48000:
                continue
            seen.add(encoding)
            sample.append(case)
            size += len(encoding)
            if len(sample) - start >= limit:
                break

    if supplied is not None:
        take([supplied], 1)
    else:
        # Only the older version's tests are available for input mining.
        path, name = call.rsplit(":", 1)
        first = versions[0]
        source = first.tree.get(path) or first.ws.files.get(path, (None,))[0]
        examples = inputs.examples(first.ws.files, name, functions[0], source)
        feed = list(islice(inputs.distinct(chain(seeds, examples)), 96 if traced else 24))
        tokens = islice(inputs.distinct(inputs.edit_tokens([v.tree for v in versions])), 32)
        stream = inputs.generate(functions, feed, tokens, source)
        take(stream, max(1, budget * 3 // 4))
    if not sample:
        raise ValueError("no usable calls, supply --input with a small JSON array")

    def batch(cases):
        columns = [run(v, call, cases, cost, code) for v in versions]
        return list(zip(*columns, strict=True))

    forward = batch(sample)
    if supplied is None and len(sample) < budget:
        pos = len(sample)
        first = select(sample, forward, feed)
        shorter = () if first is None else inputs.reduce_calls(sample[first])
        take(chain(shorter, stream), budget - pos)
        if len(sample) > pos:
            forward.extend(batch(sample[pos:]))
    reverse = list(reversed(batch(sample[::-1])))
    unstable = set()
    for i, (a, b) in enumerate(zip(forward, reverse, strict=True)):
        if inputs.key(a) != inputs.key(b):
            unstable.add(i)
    usable = [r if i not in unstable else (None,) * len(versions) for i, r in enumerate(forward)]
    best = select(sample, usable, feed)
    statistics = {
        "attempted": len(sample),
        "from_examples": len(seen.intersection(map(inputs.key, feed))),
        "selected_example": best is not None
        and inputs.key(sample[best]) in set(map(inputs.key, feed)),
        "unavailable": sum(None in a or None in b for a, b in zip(forward, reverse, strict=True)),
        "unstable": len(unstable),
        "stable": sum(None not in row for row in usable),
        "comparable": sum(None not in row and any("returns" in v for v in row) for row in usable),
        "distinct_results": sum(
            None not in row and len(set(map(inputs.key, row))) > 1 for row in usable
        ),
    }
    if best is None:
        return statistics, None
    args = sample[best]
    row = usable[best]
    if len(sample) > 1:
        # A batch can accidentally prime a cache. Two independent first
        # calls must reproduce the same result before it reaches a reviewer.
        for _ in range(2):
            if inputs.key(batch([args])[0]) != inputs.key(row):
                raise ValueError("difference did not repeat in isolation")
    return statistics, (args, row)


def describe(result, review=False):
    """Terminal view. All commands preserve the exact input and observed versions."""
    from shlex import join

    from .challenge_test import native

    obs = result["observations"]
    cost = result["cost"]
    print(
        f"{result['call']} · {obs['attempted']} inputs · {obs['stable']} stable · {cost['seconds']:.2f}s"
    )
    if "trace" in result:
        trace = result["trace"]
        print(
            f"Collected {trace['examples']} inputs during {trace['phases']['passed']} passing tests on {trace['version'][:10]}."
        )
        if trace["forwarded"]:
            print(f"{trace['forwarded']} came from method calls. The public wrapper was inferred.")
    if "exploration" in result:
        trials = result["exploration"]
        passed = [p for p in trials if p["status"] == "passed"]
        print(f"Tested {len(trials)} additional programs. {len(passed)} passed.")
        for item in passed:
            if len(item["changes"]) == 1:
                edit = item["changes"][0]
                print(
                    f"  {item['tree'][:10]} differs by one edit at {edit['path']} line {edit['line']}."
                )
    if result["status"] != "difference":
        print(
            "No reproducible difference in this sample."
            if result["status"] == "no_difference"
            else "Inconclusive. Check the inputs, dependencies and timing."
        )
        return
    if "test" in result:
        print(f"Verified the reviewed test on {result['test']['versions_checked']} versions.")
        print(result["test"]["path"])
        return
    if "extension" in result:
        reviewed = result["extension"].get("reviewed")
        if reviewed:
            print("The reviewed patch passed the extended checks twice. Inspect it with")
            print(join(["git", "apply", "--stat", reviewed["path"]]))
            return
        print("The new task retains the earlier evidence. Run its checks with")
        print(join(["mosaic", "--state", result["extension"]["state"], "recover", "--reuse"]))
        return
    call = result["call"].split(":")[-1]
    print(f"\n{call}({', '.join(ascii(a) for a in result['arguments'])})")
    if result["basis"] == "passing_programs":
        print("All versions below passed the current checks.")
    elif result["basis"] == "change_from_failing_base":
        print("The second version is the failing base. This difference may be intentional.")
    if result["basis"] == "git":
        print("Git revisions are listed in command order.")
    if result["exception_only"]:
        print("All versions raised exceptions. Check whether the input is valid.")
    for index, c in enumerate(result["choices"], 1):
        kind, value = next(iter(c["result"].items()))
        versions = ", ".join(x[:10] for x in c["versions"])
        print(f"  {index}. {versions}  {kind} {native(value)!a}")
    if result["omitted_versions"]:
        print(f"Skipped {result['omitted_versions']} versions at the comparison limit.")
    print("\nCheck the input and intended behavior before recording one answer.")
    commands = []
    for c in result["choices"]:
        dest = (
            ["--test", f"test_{call}_review.py"]
            if result["basis"] == "git"
            else ["--to", str(Path(result["replay"][2]) / f"review-{c['id'][:8]}")]
        )
        commands.append([*result["replay"], "--accept", c["id"], *dest])
    if not review:
        for index, command_line in enumerate(commands, 1):
            print(f"For answer {index}")
            print(join(command_line))
        return
    try:
        choice = input("Choose a number to review, or press Enter to skip > ").strip()
        if choice in {str(i) for i in range(1, len(commands) + 1)}:
            selected = commands[int(choice) - 1]
            if input(f"Recheck and write {selected[-1]!a}? [y/N] ").strip().lower() in ("y", "yes"):
                return selected
    except (EOFError, KeyboardInterrupt):
        print()
    print("No test or task created.")


def challenge(options, ledger=None):
    start = time.monotonic()
    extra = getattr(options, "explore", 0)
    if not 0 <= extra <= 32 or (extra and ledger is None):
        raise ValueError("use --explore with a recovery report and a limit from 0 to 32")
    if not 1 <= options.budget <= 512:
        raise ValueError("use a budget between 1 and 512 calls per version")
    if options.accept and (options.input is None or not (options.to or options.test)):
        raise ValueError(
            "replay an explicit --input and choose --to or --test to record the answer"
        )
    if (options.to or options.test) and not options.accept:
        raise ValueError("review a behavior and use --accept before recording a check")
    if options.to and ledger is None:
        raise ValueError("a new task needs an existing Mosaic report. Use --test for Git revisions")
    if options.input is not None and (options.seed or options.pytest):
        raise ValueError("single-call replay cannot include --seed or --pytest")
    dest = options.to or options.test
    if dest and (dest.exists() or dest.is_symlink()):
        raise ValueError("choose a new destination")
    supplied = (
        None
        if options.input is None
        else inputs.arguments(json.loads(options.input, object_pairs_hook=_unique))
    )
    seeds = [inputs.arguments(json.loads(x, object_pairs_hook=_unique)) for x in options.seed]
    code = digest(PROBE.read_bytes())
    cost = {"recovery_model_calls": 0, "tests": 0, "processes": 0, "calls": 0}
    if ledger is None:
        versions = revisions(options.git, options.call, bool(options.pytest))
        basis, total = "git", len(versions)
        replay = ["mosaic", "challenge", "--git", *(v.identity for v in versions)]
    else:
        report_path = (
            options.report or ledger.state / "results" / (ledger.latest() or "") / "report.json"
        )
        if not report_path.is_file():
            raise ValueError("run mosaic recover first or compare --git OLD NEW")
        versions, basis, total, current, trials = reported(ledger, report_path, 6, extra, cost)
        replay = ["mosaic", "--state", str(ledger.state), "challenge", str(report_path.resolve())]
        if extra:
            replay.extend(["--explore", str(extra)])
    traced = None
    if options.pytest:
        call, functions, observed, traced = observe_tests(
            versions, options.call, options.pytest, cost
        )
        seeds.extend(observed)
    else:
        call, functions = entry(versions, options.call)
    if ledger:
        check_programs(ledger, versions, basis, cost)
        current()
    stats, difference = compare(
        versions, call, functions, supplied, seeds, options.budget, cost, code, bool(traced)
    )
    if ledger:
        current()
    reply = {
        "basis": basis,
        "call": call,
        "versions": [v.identity for v in versions],
        "omitted_versions": total - len(versions),
        "observations": stats,
        "cost": cost,
    }
    if extra:
        reply["exploration"] = trials
    if traced:
        reply["trace"] = traced
    if not difference:
        if options.accept:
            raise ValueError("reviewed difference no longer reproduces")
        reply["status"] = (
            "no_difference" if stats["comparable"] and not stats["unstable"] else "inconclusive"
        )
    else:
        args, values = difference
        replay.extend(["--call", call, "--input", inputs.key(args)])
        groups = {}
        for v, y in zip(versions, values, strict=True):
            groups.setdefault(inputs.key(y), []).append(v.identity)
        # A focused Git replay can select just one file when several changed.
        # Bind both entire commits, independently of target discovery.
        # A replacement Git object can also change bytes under the same ref.
        trees = (
            [
                digest([(p, digest(data), mode) for p, (data, mode) in sorted(v.ws.files.items())])
                for v in versions
            ]
            if not ledger
            else []
        )
        binding = [code, call, inputs.key(args), values, reply["versions"], trees]
        if ledger:
            binding.extend([report_path.parent.name, versions[0].fingerprint])
        choices = [
            {"result": json.loads(value), "versions": ids, "id": digest([binding, value])[:20]}
            for value, ids in groups.items()
        ]
        reply.update(
            status="difference",
            arguments=args,
            choices=choices,
            replay=replay,
            exception_only=all("raises" in v for v in values),
        )
        if options.accept:
            chosen = next((c for c in choices if c["id"] == options.accept), None)
            if not chosen:
                raise ValueError("reviewed choice changed or unknown")
            if options.to:
                check = command(call, [args], chosen["result"])
                for v in versions:
                    with v.ws.checkout(v.tree) as root:
                        v.ws.require_fingerprint(v.fingerprint)
                        res = execute(root, check, v.ws.spec.get("timeout", 30))
                        cost["tests"] += 1
                        if (
                            res["status"] != "exit"
                            or res["exit"] != int(v.identity not in chosen["versions"])
                            or read_tree(root, v.tree) != v.tree
                            or digest(PROBE.read_bytes()) != code
                        ):
                            raise ValueError("reviewed check did not reproduce on all versions")
                current()
                reviewed = None
                if extra and basis == "passing_programs":
                    reviewed = next(v.tree for v in versions if v.identity in chosen["versions"])
                reply["extension"] = extend(
                    ledger,
                    report_path,
                    {"review/" + chosen["id"]: check},
                    options.to,
                    reviewed=reviewed,
                )
                if reviewed is not None:
                    cost["tests"] += reply["extension"]["reviewed"]["commands"]
            else:
                from .challenge_test import export

                reply["test"] = export(
                    versions,
                    call,
                    args,
                    values,
                    chosen,
                    options.test,
                    cost,
                    current if ledger else None,
                )
            reply["accepted"] = chosen["id"]
    cost["seconds"] = round(time.monotonic() - start, 6)
    return reply
