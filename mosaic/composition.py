"""Move one independently observed operation between competing Python bodies."""

from __future__ import annotations

import ast
import itertools
import re
import symtable
import warnings
from collections import Counter, defaultdict
from dataclasses import dataclass

from .edits import Edit, bits
from .propagation import _parse, _span

# Bound both syntax work and the code included in the local report.
MAX_FILE = 32_768
MAX_PROPOSALS = 48
BUILTINS = {"len", "range", "sorted", "abs", "sum", "min", "max"}


@dataclass(frozen=True)
class Rule:
    kind: str
    key: str
    text: str
    line: int
    start: int
    end: int
    dependencies: frozenset[str]


@dataclass
class Body:
    source: str
    mask: int
    line: int
    rules: list[Rule]
    shadowed: set[str]
    fn: ast.FunctionDef
    conditions: dict


def _symbols(text):
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            return symtable.symtable(text, "<operation>", "exec")
    except (ValueError, SyntaxError, RecursionError, OverflowError):
        return None


def _writes(scope):
    # The compiler accounts for imports, exception targets and match captures
    # which need not contain a Name node in Store context.
    return {
        s.get_name()
        for s in scope.get_symbols()
        if s.is_assigned() or s.is_imported() or s.is_declared_global() or s.is_nonlocal()
    }


def _reads(guard):
    # Reparse the detached guard under an empty signature. A comprehension
    # binds its target only inside its own scope, never in an earlier test.
    scope = _symbols("def _fragment():\n" + guard)
    if scope is None:
        return None
    todo = scope.get_children()
    names = set()
    while todo:
        current = todo.pop()
        todo.extend(current.get_children())
        names.update(
            s.get_name() for s in current.get_symbols() if s.is_referenced() and s.is_global()
        )
    return frozenset(names)


def _rules(text, fn, body, indent, shadowed):
    args = {a.arg for a in (*fn.args.posonlyargs, *fn.args.args, *fn.args.kwonlyargs)}
    nodes = list(ast.walk(ast.Module(body=body, type_ignores=[])))
    stable = args - shadowed
    # A leading early return can be moved without taking the other arm.
    # Only take a condition and result that need no earlier assignments.
    for stmt in body[:4]:
        if not isinstance(stmt, ast.If):
            break
        if len(stmt.body) == 1 and isinstance(stmt.body[0], ast.Return):
            first = stmt.body[0]
            a, _ = _span(text, stmt)
            _, b = _span(text, first)
            if b - a <= 512:
                used = _reads(indent + text[a:b])
                if used is not None and used <= stable | (BUILTINS - shadowed):
                    yield Rule("guard", "", text[a:b], stmt.lineno, a, b, used)
        if stmt.orelse:
            break
    for node in nodes:
        if isinstance(node, ast.Call) and not node.keywords:
            call = node.func
            arg = None
            if (
                isinstance(call, ast.Attribute)
                and call.attr
                in {"lower", "upper", "strip", "lstrip", "rstrip", "casefold", "replace"}
                and all(isinstance(a, ast.Constant) for a in node.args)
            ):
                arg = call.value
            elif (
                isinstance(call, ast.Name) and call.id in {"abs", "sorted"} and len(node.args) == 1
            ):
                arg = node.args[0]
            if isinstance(arg, ast.Name) and arg.id in stable and node.lineno == node.end_lineno:
                a, b = _span(text, node)
                names = {arg.id}
                if isinstance(call, ast.Name):
                    names.add(call.id)
                if not names & shadowed:
                    yield Rule("normalize", arg.id, text[a:b], node.lineno, a, b, frozenset(names))
        if isinstance(node, ast.Compare) and len(node.ops) == 1:
            rhs = node.comparators[0]
            if not (
                isinstance(rhs, ast.Name)
                and rhs.id in stable
                or isinstance(rhs, ast.Constant)
                and type(rhs.value) is int
                and rhs.value.bit_length() <= 128
            ):
                continue
            _, a = _span(text, node.left)
            b, _ = _span(text, rhs)
            if match := re.fullmatch(r"[ \t]*([<>]=?)[ \t]*", text[a:b]):
                key = rhs.id if isinstance(rhs, ast.Name) else str(rhs.value)
                yield Rule(
                    "bound",
                    key,
                    match[1],
                    node.lineno,
                    a + match.start(1),
                    a + match.end(1),
                    frozenset({key} if isinstance(rhs, ast.Name) else ()),
                )


def _bodies(text, module):
    if len(module.body) > 128:
        return
    # Use Python line boundaries even when a literal contains a form feed.
    lines = re.split(r"(?<=\n)|(?<=\r)(?!\n)", text)
    names = Counter(n.name for n in module.body if isinstance(n, ast.FunctionDef))
    for fn in module.body:
        if not isinstance(fn, ast.FunctionDef) or fn.decorator_list or names[fn.name] != 1:
            continue
        body = fn.body[1:] if ast.get_docstring(fn) is not None else fn.body
        if not body or body[0].lineno <= fn.lineno or fn.end_lineno - fn.lineno > 128:
            continue
        start = body[0].lineno - 1
        indent = lines[start][: body[0].col_offset]
        if not re.fullmatch(r"[ \t]{1,16}", indent):
            continue
        head, tail = "".join(lines[:start]), "".join(lines[fn.end_lineno :])
        yield (fn.name, head, tail, indent), body[0].lineno, fn, body


def _source(space, mask, rule, *, covered=False):
    # Locate added bytes in the donor's coordinates. Never credit unchanged
    # context, a deleted span, or a different file just for being nearby.
    origins = shift = 0
    for bit in sorted(bits(mask), key=lambda b: space.items[b].key()):
        e = space.items[bit]
        left = e.start + shift
        right = left + len(e.text or "")
        if right > left:
            match = left < rule.end and rule.start < right
            if covered:
                match = rule.start <= left and right <= rule.end
            if match:
                origins |= bit
        shift += right - left - (e.end - e.start)
    return origins


def _variants(key, host, donor):
    _, head, _, indent = key
    source = host.source
    known = {(r.kind, r.key, r.text) for r in host.rules}
    newline = "\r\n" if head.endswith("\r\n") else "\n"
    for r in donor.rules:
        if r.dependencies & host.shadowed or (r.kind, r.key, r.text) in known or len(r.text) > 512:
            continue
        if r.kind == "bound":
            for old in host.rules:
                if old.kind == "bound" and old.key == r.key and old.text[0] == r.text[0]:
                    yield r, old.line, old, source[: old.start] + r.text + source[old.end :]
        else:
            prefix = r.text if r.kind == "guard" else f"{r.key} = {r.text}"
            yield r, host.line, None, head + indent + prefix + newline + source[len(head) :]


def _single(space, tree):
    """Predeclare each shift and its possible joins. Measure them as search trials."""
    from .edits import Space
    from .offsets import proposals as offsets

    (mask,) = space.originals
    changed = [path for path, text in tree.items() if text != space.base[path]]
    if not mask or len(changed) != 1:
        return
    (path,) = changed
    source = tree[path]
    if not source or not path.endswith(".py") or len(source) > MAX_FILE:
        return
    raw = source.encode()
    old = space.base[path]
    seen = {old, source}
    # Only touch contexts absent from the base, then follow source order.
    direct = offsets(space.base, tree, lexical=True, changed_only=True)
    for index, (move, moved) in enumerate(itertools.islice(direct, 8)):
        text = moved[path]
        if text in seen:
            continue
        seen.add(text)
        part = raw[move.start : move.stop].decode()
        metadata = {"anchor": mask, "provider": mask, "origins": 0, "experiment": index}
        # A changed literal or comparison operator may remove a submitted
        # atom in its entirety. Do not credit it as surviving source.
        if move.role == "closure" or part not in move.replacement:
            start = len(raw[: move.start].decode())
            site = Rule("offset", "", "", move.line, start, start + len(part), frozenset())
            replaced = _source(space, mask, site, covered=True)
            if replaced:
                metadata["overwritten"] = replaced
        yield (
            Edit(path, 0, len(old or ""), text, True),
            {
                **metadata,
                "kind": "offset",
                "role": move.role,
                "shift": move.shift,
                "from": move.line,
                "to": move.line,
            },
        )
        if not part.isidentifier():
            continue
        # Reuse the same two-body algorithm. Its temporary coordinates
        # never become input masks, worker snapshots or attribution votes.
        pair = [tree, moved]
        try:
            local = Space(space.base, pair, expand=False)
        except ValueError:
            continue
        for edit, site in alternatives(local, pair, version=4):
            if site["kind"] not in ("choice", "limit") or edit.text in seen:
                continue
            seen.add(edit.text)
            yield edit, {**site, **metadata, "offset_first": site["anchor"] == local.originals[1]}


def alternatives(space, snapshots, *, version=5):
    """Combine peers or build an experimental peer for a single submission."""
    if version >= 5 and len(snapshots) == 1:
        yield from _single(space, snapshots[0])
        return
    if not 2 <= len(snapshots) <= 64:
        return
    from . import local_choice

    groups = defaultdict(list)
    bases = {}
    used = set()
    for mask, tree in zip(space.originals, snapshots, strict=True):
        paths = {space.items[b].path for b in bits(mask)}
        if len(paths) != 1:
            continue
        (path,) = paths
        source = tree[path]
        if not source or not path.endswith(".py") or len(source) > MAX_FILE:
            continue
        module = _parse(source)
        if not module:
            continue
        old = space.base[path]
        if old is not None and path not in bases:
            original = _parse(old) if len(old) <= MAX_FILE else None
            bases[path] = {key for key, *_ in _bodies(old, original)} if original else set()
        used.add((path, source))
        scopes = _symbols(source)
        if scopes is None:
            continue
        bindings = _writes(scopes) & BUILTINS
        if any(isinstance(n, ast.alias) and n.name == "*" for n in ast.walk(module)):
            bindings = BUILTINS
        for key, line, fn, body in _bodies(source, module):
            if (old is None and len(module.body) != 1) or (
                old is not None and key not in bases[path]
            ):
                continue
            nested = (
                ast.FunctionDef,
                ast.AsyncFunctionDef,
                ast.ClassDef,
                ast.Lambda,
                ast.Yield,
                ast.YieldFrom,
                ast.NamedExpr,
            )
            nodes = list(ast.walk(ast.Module(body=body, type_ignores=[])))
            if any(isinstance(n, nested) for n in nodes):
                continue
            scopes_for_fn = [
                s
                for s in scopes.get_children()
                if s.get_name() == fn.name
                and s.get_lineno() == fn.lineno
                and s.get_type() == "function"
            ]
            if len(scopes_for_fn) != 1:
                continue
            scope = scopes_for_fn[0]
            # Older Python versions give comprehensions their own symbol table.
            targets = {
                n.id for n in nodes if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)
            }
            shadowed = (
                bindings | _writes(scope) | targets | (set(scope.get_parameters()) & BUILTINS)
            )
            rules = list(itertools.islice(_rules(source, fn, body, key[3], shadowed), 16))
            conditions = local_choice.selectors(fn, shadowed) if version >= 3 else {}
            groups[path, key].append(Body(source, mask, line, rules, shadowed, fn, conditions))

    pairs = limit_pairs = 0

    def for_host(path, key, host, peers):
        nonlocal pairs, limit_pairs
        old = space.base[path]
        mask = host.mask
        for donor in peers:
            if donor.mask == mask:
                continue
            streams = []
            if pairs < 128 and host.conditions.keys() & donor.conditions.keys():
                pairs += 1
                streams.append(local_choice.alternatives(host, donor))
            if version >= 4 and limit_pairs < 128 and ("+" in donor.source or "-" in donor.source):
                limit_pairs += 1
                streams.append(local_choice.limits(host, donor))
            for text, start, stop, line, to, meta in itertools.chain.from_iterable(streams):
                if text == old or (path, text) in used:
                    continue
                rule = Rule(meta["kind"], "", "", line, start, stop, frozenset())
                origins = _source(space, donor.mask, rule)
                if not origins & ~mask:
                    continue
                used.add((path, text))
                yield (
                    Edit(path, 0, len(old or ""), text, True),
                    {
                        **meta,
                        "function": key[0],
                        "anchor": mask,
                        "provider": donor.mask,
                        "origins": origins,
                        "from": line,
                        "to": to,
                    },
                )
            for r, to, replaced, text in _variants(key, host, donor):
                if text == old or (path, text) in used:
                    continue
                origins = _source(space, donor.mask, r)
                if not origins & ~mask or not mask & ~origins or not _parse(text):
                    continue
                used.add((path, text))
                # The expression that suggested the change can itself disappear.
                # Preserve the anchor as a nomination witness, but withhold credit
                # for any atom whose entire insertion is replaced.
                overwritten = (
                    _source(space, mask, replaced, covered=True)
                    if replaced is not None and version >= 2
                    else 0
                )
                yield (
                    Edit(path, 0, len(old or ""), text, True),
                    {
                        "kind": r.kind,
                        "function": key[0],
                        "anchor": mask,
                        **({"overwritten": overwritten} if overwritten else {}),
                        "provider": donor.mask,
                        "origins": origins,
                        "from": r.line,
                        "to": to,
                    },
                )

    # Round robin prevents a long first implementation from taking all slots.
    streams = [
        for_host(path, key, host, peers)
        for (path, key), peers in groups.items()
        if len(peers) > 1
        for host in peers
    ]
    for batch in itertools.zip_longest(*streams):
        yield from filter(None, batch)


def _experiments(space, rows, target):
    """Recheck the live row table after each displacement."""
    groups = defaultdict(list)
    for bit, site in space.compositions.items():
        if "experiment" in site and space.valid(bit):
            groups[site["experiment"]].append((bit, site))
    for members in groups.values():
        trial, meta = members[0]
        before = rows.get(meta["anchor"])
        if before is None or meta["kind"] != "offset":
            continue
        yield trial, {"arm": "compose", "edit": trial, "offset": True}
        after = rows.get(trial)
        if after is None or not after & ~before:
            continue
        joint = before | after

        def priority(pair, joint=joint):
            bit, site = pair
            prefer = "choice" if joint == target else "limit"
            return site["kind"] != prefer, len(space.items[bit].text), bit

        for bit, _ in sorted(members[1:], key=priority):
            yield (
                bit,
                {
                    "arm": "compose",
                    "edit": bit,
                    "trial": trial,
                    "joint": joint,
                    "gained": after & ~before,
                },
            )


def proposals(space, rows, target):
    if any("experiment" in s for s in space.compositions.values()):
        yield from _experiments(space, rows, target)
        return

    def ranked():
        for bit, site in space.compositions.items():
            a, b = rows.get(site["anchor"]), rows.get(site["provider"])
            if not a or not b or not space.valid(bit):
                continue
            guard = site["kind"] in ("guard", "choice")
            if guard and not (a & ~b and b & ~a):
                continue
            rank = (
                -int(guard and a | b == target),
                -a.bit_count(),
                site["kind"] == "normalize",
                -(a | b).bit_count(),
                -b.bit_count(),
                len(space.items[bit].text),
                bit,
            )
            yield rank, bit, {"arm": "compose", "edit": bit, "joint": a | b}

    for _, bit, why in sorted(ranked()):
        yield bit, why
