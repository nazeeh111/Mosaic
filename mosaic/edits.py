"""A common coordinate system for independent runs.

Masks are local to a space. Only file contents, never mask numbers, identify
a candidate across sessions. Structural compatibility is deliberately weak.
"""

from __future__ import annotations

import ast
import difflib
import itertools
import re
import warnings
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass

from .analogy import variants
from .branches import alternatives

Tree = dict[str, str | None]  # Explicit None for an absent path.


def satisfies(base, tree, requires):
    """A dependency means actual changes to the materialized bytes."""
    return all(
        tree[p] == base[p] or all(tree[q] != base[q] for q in deps) for p, deps in requires.items()
    )


def bits(mask: int) -> Iterator[int]:
    if mask < 0:
        raise ValueError("negative edit mask")
    while mask:
        low = mask & -mask
        yield low
        mask ^= low


@dataclass(frozen=True)
class Edit:
    path: str
    start: int
    end: int
    text: str | None
    file: bool = False  # Whole-file creation or removal.

    def key(self):
        return self.path, self.start, self.end, self.file, self.text is None, self.text

    def collides(self, other: Edit) -> bool:
        if self.path != other.path:
            return False
        if self.file or other.file:
            return True
        if self.start == self.end and other.start == other.end:
            return self.start == other.start
        return self.start < other.end and other.start < self.end


def _offsets(parts):
    return list(itertools.accumulate(map(len, parts), initial=0))


def _changes(a, b):
    # Repeated lines are important for small functions. On large files the
    # popularity heuristic bounds quadratic matching on boilerplate.
    matcher = difflib.SequenceMatcher(None, a, b, autojunk=max(len(a), len(b)) > 1200)
    for op, i, j, k, l in matcher.get_opcodes():
        if op != "equal":
            yield i, j, k, l


def edits(path: str, old: str | None, new: str | None) -> Iterator[Edit]:
    if old == new:
        return
    if old is None or new is None:
        yield Edit(path, 0, len(old or ""), new, True)
        return
    a, b = old.splitlines(True), new.splitlines(True)
    offsets = _offsets(a)
    for i, j, k, l in _changes(a, b):
        if j - i == l - k and j - i <= 16:
            # Preserve independent changes on a single line. Never split a
            # token or invent text. A run of inserted lines stays intact.
            for p, q in zip(range(i, j), range(k, l)):
                if len(a[p]) + len(b[q]) > 4096:
                    yield Edit(path, offsets[p], offsets[p + 1], b[q])
                    continue
                left, right = (re.findall(r"\w+|[ \t]+|\r\n|[^\w \t]", s) for s in (a[p], b[q]))
                pos = _offsets(left)
                for u, v, x, y in _changes(left, right):
                    yield Edit(path, offsets[p] + pos[u], offsets[p] + pos[v], "".join(right[x:y]))
        else:
            yield Edit(path, offsets[i], offsets[j], "".join(b[k:l]))


def _bindings(source):
    """Names introduced in Python. Hints cannot exclude a candidate."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            root = ast.parse(source or "")
    except (SyntaxError, ValueError, RecursionError):
        return set()
    names = set()
    for node in ast.walk(root):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            names.add(node.id)
        elif isinstance(node, ast.alias):
            names.add(node.asname or node.name.split(".")[0])
    return names


def _inversions(base, originals):
    """Subtract a shared sub-edit from a larger, incompatible replacement.

    Two independent runs may have made the same damaging change. Removing an
    entire donor loses the good part too. Instead require the inserted text
    to be unique in a wider replacement, plus a shared lexical anchor at
    the same base site. No recursive rewrites or invented tokens.
    """
    recipes = {}
    for host in originals:
        if host.file or not host.text or len(host.text) > 8192:
            continue
        source = base[host.path]
        if not source:
            continue
        for part in originals:
            if (
                part.path != host.path
                or part.file
                or part == host
                or not part.text
                or not host.start <= part.start <= part.end <= host.end
                or (part.start, part.end) == (host.start, host.end)
                or not 3 <= len(part.text.strip()) <= 160
                or host.text.count(part.text) != 1
            ):
                continue
            left, _, right = host.text.partition(part.text)
            before = source[host.start : part.start]
            after = source[part.end : host.end]

            def words(t):
                return re.findall(r"\w+", t)

            prefix = words(before)[-2:]
            suffix = words(after)[:2]
            if not (
                (len(prefix) == 2 and words(left)[-2:] == prefix)
                or (len(suffix) == 2 and words(right)[:2] == suffix)
            ):
                continue
            replacement = left + source[part.start : part.end] + right
            if replacement == source[host.start : host.end]:
                continue
            derived = Edit(host.path, host.start, host.end, replacement)
            if derived not in originals:
                recipes.setdefault(derived, (host, part))
            if len(recipes) >= 64:
                return recipes
    return recipes


def _fragments(text, changes):
    """Locate complete observed guards and return values inside individual edits."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            module = ast.parse(text)
    except (ValueError, SyntaxError, RecursionError):
        return
    # Build the parent map in the original breadth-first order with one traversal.
    parents = {}
    queue = [module]
    for parent in queue:
        for child in ast.iter_child_nodes(parent):
            parents[child] = parent
            queue.append(child)
    # Python counts physical CR, LF and CRLF lines. str.splitlines also
    # splits on formfeeds and a handful of other Unicode characters.
    offsets = [0, *(m.end() for m in re.finditer(r"\r\n?|\n", text)), len(text)]
    spans = []
    shift = 0
    for e in sorted(changes, key=Edit.key):
        if e.text and len(e.text) <= 8192 and not e.file:
            spans.append((e, e.start + shift))
        shift += len(e.text or "") - (e.end - e.start)
    for node, ancestor in parents.items():
        if isinstance(node, ast.If):
            value = node.test
            controls = {n.id for n in ast.walk(value) if isinstance(n, ast.Name)}
        elif isinstance(node, ast.Return) and node.value is not None:
            value = node.value
            controls = set()
        else:
            continue
        owner = []
        args = None
        while ancestor in parents:
            if isinstance(node, ast.Return) and isinstance(ancestor, ast.If) and args is None:
                controls.update(n.id for n in ast.walk(ancestor.test) if isinstance(n, ast.Name))
            if isinstance(ancestor, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                owner.append(ancestor.name)
                if args is None and hasattr(ancestor, "args"):
                    args = {a.arg for a in ast.walk(ancestor.args) if isinstance(a, ast.arg)}
            ancestor = parents[ancestor]
        common = controls & (args or set())
        if not common:
            continue
        line = offsets[value.lineno - 1]
        pos = line + len(text[line : offsets[value.lineno]].encode()[: value.col_offset].decode())
        for edit, start in spans:
            if start <= pos < start + len(edit.text):
                expr = ast.get_source_segment(text, value)
                if expr and len(expr) <= 512 and edit.text.startswith(expr, pos - start):
                    yield edit, (tuple(owner), type(node)), common, expr, pos - start
                break


def _exchange(snapshots, sources, existing):
    """Pair guards with values witnessed in independent rewrites of one scope."""
    fragments = defaultdict(list)
    seen = set()
    for tree, changes in zip(snapshots, sources):
        for path in sorted(
            {
                e.path
                for e in changes
                if e.path.endswith(".py")
                and e.text
                and not e.file
                and ("return" in e.text or "if " in e.text)
            }
        ):
            if (path, tree[path]) in seen:
                continue
            seen.add((path, tree[path]))
            active = [e for e in changes if e.path == path]
            for edit, owner, guard, value, pos in _fragments(tree[path], active):
                part = (edit, guard, value, pos)
                if part not in fragments[path, owner]:
                    fragments[path, owner].append(part)
    # Keep the closest observed expressions across ALL scopes. A prefix
    # of permutations biases both the language of edits and the earlier
    # runs in the input stream. Bound per-host comparisons for large pools.
    ranked = {}
    owners = defaultdict(int)
    for i, src in enumerate(sources):
        for edit in src:
            owners[edit] |= 1 << i
    for group in fragments.values():

        def order(part):
            edit, guard, expr, pos = part
            return tuple(sorted(guard)), len(expr), expr, edit.key(), pos

        ordered = sorted(group, key=order)
        for i, (e, guard, old, pos) in enumerate(ordered):
            # Adjacent lengths among matching guard signatures are cheap
            # neighbors even for a function edited by hundreds of runs.
            neighbors = ordered[max(0, i - 8) : i] + ordered[i + 1 : i + 9]
            for origin, other, new, _ in neighbors:
                if old == new or not guard & other or owners[e] & owners[origin]:
                    continue
                replacement = e.text[:pos] + new + e.text[pos + len(old) :]
                swap = Edit(e.path, e.start, e.end, replacement)
                if swap in existing:
                    continue
                size = sum(max(j - i, l - k) for i, j, k, l in _changes(old, new))
                rank = (len(guard ^ other), size, len(replacement), e.key(), origin.key())
                if swap not in ranked or rank < ranked[swap][0]:
                    ranked[swap] = (rank, e, origin, size)
    keep = sorted(ranked, key=lambda e: (ranked[e][0], e.key()))[:64]
    return {e: ranked[e][1:] for e in keep}


class Space:
    def __init__(
        self,
        base: Tree,
        snapshots: list[Tree],
        requires: dict[str, list[str]] | None = None,
        *,
        expand=True,
        assignments=False,
        simplify=False,
        propagate=False,
        compose=False,
        composition_version=5,
        scoped=True,
        fragments=(),
        excerpts=(),
        project=True,
        align=True,
        hooks=True,
        repeat_calls=True,
    ):
        self.base = base
        self.required = requires or {}
        # A trajectory often changes one file at a time. Align a distinct
        # version once, retaining every snapshot and its exact edit set.
        versions = defaultdict(dict)

        def decompose(tree):
            result = set()
            for path, text in tree.items():
                if text == base[path]:
                    continue
                column = versions[path]
                if text not in column:
                    column[text] = tuple(edits(path, base[path], text))
                result.update(column[text])
            return result

        sources = []
        for tree in snapshots:
            if tree.keys() != base.keys():
                raise ValueError("snapshot paths differ from task")
            sources.append(decompose(tree))
        unique = sorted(set().union(*sources), key=Edit.key)
        partial = []
        fragments = list(fragments)
        self.excerpts = list(excerpts)
        observations = [*fragments, *self.excerpts]
        for i, part in enumerate(observations):
            if i < len(fragments):
                if (
                    not part
                    or not part.keys() < base.keys()
                    or any(part[p] == base[p] for p in part)
                ):
                    raise ValueError("expected changes on a strict subset of editable files")
            elif (
                len(part) != 1
                or not part.keys() <= base.keys()
                or any(part[p] == base[p] for p in part)
            ):
                raise ValueError("invalid excerpt proposal")
            partial.append(decompose(part))
        # Keep complete-input masks stable. File observations expand the edit
        # vocabulary without supplying an outcome on the unobserved files.
        unique.extend(sorted(set().union(*partial).difference(unique), key=Edit.key))
        if len(unique) > 1024:
            raise ValueError("over 1024 edits, scope the task to fewer source paths or snapshots")
        inversions = _inversions(base, unique) if expand else {}
        unique.extend(sorted(inversions, key=Edit.key))
        swaps = _exchange(snapshots, sources, set(unique)) if expand else {}
        unique.extend(sorted(swaps, key=Edit.key))
        transfers = variants(snapshots, sources, set(unique)) if assignments and expand else {}
        unique.extend(sorted(transfers, key=Edit.key))
        self.items = {1 << i: e for i, e in enumerate(unique)}
        index = {e: b for b, e in self.items.items()}
        self.originals = [sum(index[e] for e in src) for src in sources]
        self.fragments = [sum(index[e] for e in src) for src in partial]
        self.assignments = {
            index[e]: (index[host], index[source], self.originals[owner], src, dst)
            for e, (host, source, owner, src, dst) in transfers.items()
        }
        self.recipes = {
            index[e]: (index[host], index[part]) for e, (host, part) in inversions.items()
        }
        self.swaps = {index[e]: (index[h], index[d]) for e, (h, d, _) in swaps.items()}
        self.exchange_size = {index[e]: size for e, (_, _, size) in swaps.items()}
        self.branches = {}
        if simplify and expand:
            for choice, site in alternatives(self):
                edit = Edit(choice.path, choice.start, choice.stop, choice.replacement)
                if edit in index:
                    continue
                bit = 1 << len(self.items)
                self.branches[bit] = site
                self.items[bit] = edit
                index[edit] = bit
        self.project = project and scoped and propagate and expand
        self.align = self.project and align
        self.hooks = self.align and hooks
        self.repeat_calls = self.hooks and repeat_calls
        self.propagated = {}
        if propagate and expand:
            from .propagation import alternatives as extensions

            for edit, site in extensions(self, scoped=scoped):
                if edit in index:
                    continue
                bit = 1 << len(self.items)
                self.propagated[bit] = site
                self.items[bit] = edit
                index[edit] = bit
                if len(self.propagated) >= 16:
                    break
        self.reconstructions = {}
        self.compositions = {}
        if compose and expand:
            from .composition import MAX_PROPOSALS
            from .composition import alternatives as combine

            for edit, site in itertools.islice(
                combine(self, snapshots, version=composition_version), MAX_PROPOSALS
            ):
                if edit not in index:
                    bit = 1 << len(self.items)
                    self.items[bit] = edit
                    self.compositions[bit] = site
                    index[edit] = bit
        self.full = (1 << len(self.items)) - 1
        self.conflicts = {b: 0 for b in self.items}
        self.paths = defaultdict(int)
        for bit, edit in self.items.items():
            self.paths[edit.path] |= bit
        for p in self.paths.values():
            for b, c in itertools.combinations(bits(p), 2):
                if self.items[b].collides(self.items[c]):
                    self.conflicts[b] |= c
                    self.conflicts[c] |= b
        # A fused guard replaces its source conditions, including insertion
        # atoms at the exact boundary of a guarded statement.
        for b, site in self.propagated.items():
            for origin in site.get("origins", ()):
                self.conflicts[b] |= origin
                self.conflicts[origin] |= b
            if site["kind"] == "hook":
                # Preserve the empty hook even during fallback search. A
                # second registration can come from any donor or synthesis.
                start, end = site["preserve"]
                for other in bits(self.paths[site["path"]] & ~b):
                    e = self.items[other]
                    if (
                        e.file
                        or (e.start < end and start < e.end)
                        or (e.start == e.end and start <= e.start <= end)
                    ):
                        self.conflicts[b] |= other
                        self.conflicts[other] |= b
        self._restricted = sum(b for b, conflicts in self.conflicts.items() if conflicts)
        self.needs = [
            (self.paths[p], self.paths[q]) for p, qs in (requires or {}).items() for q in qs
        ]
        self.wrappers = self._wrappers()
        self.needs.extend(self.wrappers.items())
        self.needs.extend(
            (b, site["provider"]) for b, site in self.propagated.items() if "provider" in site
        )
        self.hints = self._dependencies(versions, index)
        self._parses = {}
        for mask, tree in zip(self.originals, snapshots):
            if self.render(mask) != tree:
                raise ValueError("edit decomposition did not round trip")
        for mask, part in zip(self.fragments, observations, strict=True):
            if self.render(mask) != base | part:
                raise ValueError("partial edit decomposition did not round trip")

    def _wrappers(self):
        """Pair fragments of a single-line wrap or unwrap.

        Require the same donors, a closing delimiter on its own and one
        unmatched opening delimiter. An independent change *inside* the
        wrapper can still be transplanted from another snapshot.
        """
        pairs = {}
        masks = set(self.originals + self.fragments)
        for mask in sorted(masks):
            active = list(bits(mask))
            for first, second in itertools.pairwise(active):
                a, b = self.items[first], self.items[second]
                if a.file or b.file or a.path != b.path or first in pairs or second in pairs:
                    continue
                base = self.base[a.path]
                if "\n" in base[a.start : b.end]:
                    continue
                if a.start == a.end and b.start == b.end:
                    left, right = a.text, b.text
                elif not a.text and not b.text:
                    left, right = base[a.start : a.end], base[b.start : b.end]
                else:
                    continue
                opening = {")": "(", "]": "[", "}": "{"}.get(right.strip())
                if (
                    opening
                    and "\n" not in left + right
                    and left.count(opening) == 1
                    and right.strip() not in left
                    and all(bool(m & first) == bool(m & second) for m in masks)
                ):
                    pairs[first] = second
                    pairs[second] = first
        return pairs

    def drop(self, mask, bit):
        return mask & ~(bit | self.wrappers.get(bit, 0))

    def _dependencies(self, versions, index):
        # Provider hints require both a new Python binding and a matching
        # assignment/import/definition inside one edit. Reject edits lacking
        # the necessary text before parsing a potentially large module.
        possible = re.compile(r"\b(?:def|class|import|as)\s|\b\w+\s*=(?!=)")
        providers = defaultdict(int)
        existing = {}
        for path, column in versions.items():
            if not path.endswith(".py"):
                continue
            for source, changes in column.items():
                candidates = [e for e in changes if e.text and possible.search(e.text)]
                if not candidates:
                    continue
                if path not in existing:
                    existing[path] = _bindings(self.base[path])
                added = _bindings(source) - existing[path]
                for edit in candidates:
                    for name in added.intersection(re.findall(r"\w+", edit.text)):
                        if re.search(
                            r"\b(?:def|class|import|as)\s+"
                            + re.escape(name)
                            + r"\b|\b"
                            + re.escape(name)
                            + r"\s*=(?!=)",
                            edit.text,
                        ):
                            providers[name] |= index[edit]
        if not providers:
            return {}
        hints = {}
        for b, e in self.items.items():
            if not e.path.endswith(".py"):
                continue
            if e.path not in existing:
                existing[e.path] = _bindings(self.base[e.path])
            deps = 0
            for name in re.findall(r"\w+", e.text or ""):
                if name in existing[e.path]:
                    continue
                target = providers.get(name, 0)
                if target.bit_count() == 1 and target != b:
                    deps |= target
            if deps:
                hints[b] = deps
        return hints

    def parses(self, mask):
        """A cheap ranking signal. The target runtime still decides correctness."""
        for path, locations in self.paths.items():
            group = locations & mask
            if not path.endswith(".py") or not group:
                continue
            if group not in self._parses:
                source = self.render(group)[path]
                try:
                    with warnings.catch_warnings():
                        warnings.simplefilter("ignore", SyntaxWarning)
                        ast.parse(source or "")
                except (ValueError, SyntaxError, RecursionError):
                    self._parses[group] = False
                else:
                    self._parses[group] = True
            if not self._parses[group]:
                return False
        return True

    def matches_excerpt(self, tree):
        return (
            bool(self.excerpts)
            and {p: t for p, t in tree.items() if t != self.base[p]} in self.excerpts
        )

    def register(self, tree, origins):
        """Add a complete reconstruction after a measured intervention.

        Its file changes travel as one unit. They cannot mix with arbitrary
        subsets of prior edits or with a different reconstruction.
        """
        import os

        if tree.keys() != self.base.keys() or not origins or origins & ~self.full:
            raise ValueError("invalid reconstruction")
        original = self.full
        mask = 0
        for path, before in sorted(self.base.items()):
            after = tree[path]
            if after == before:
                continue
            if before is None or after is None:
                edit = Edit(path, 0, len(before or ""), after, True)
            else:
                start = len(os.path.commonprefix((before, after)))
                tail = len(os.path.commonprefix((before[start:][::-1], after[start:][::-1])))
                edit = Edit(path, start, len(before) - tail, after[start : len(after) - tail])
            bit = 1 << len(self.items)
            self.items[bit] = edit
            mask |= bit
            self.paths[path] |= bit
            self.conflicts[bit] = original
        if not mask or len(self.items) > 2048:
            raise ValueError("scope preservation to fewer files")
        for bit in bits(original):
            self.conflicts[bit] |= mask
        if mask.bit_count() > 1:
            group = list(bits(mask))
            self.needs.extend(zip(group, group[1:] + group[:1], strict=True))
        self.full |= mask
        self._restricted = self.full
        self.reconstructions[mask] = origins
        if not self.valid(mask) or self.render(mask) != tree:
            raise ValueError("invalid reconstruction")
        return mask

    def inputs(self, mask):
        if mask in self.reconstructions:
            return self.reconstructions[mask]
        # Simplifications reuse base text. Supporting votes are not donor bytes.
        result = mask & ~sum(self.branches) & ~sum(self.propagated)
        for b in bits(mask):
            if b in self.compositions:
                site = self.compositions[b]
                kept = site["anchor"] & ~site.get("overwritten", 0)
                result = (result ^ b) | kept | site["origins"]
            for source in self.propagated.get(b, {}).get("origins", ()):
                result |= source
            rule = self.recipes.get(b) or self.swaps.get(b) or self.assignments.get(b, ())[:2]
            if rule:
                host, part = rule
                result = (result ^ b) | host | part
        return result

    def valid(self, mask: int) -> bool:
        return (
            not mask & ~self.full
            and not any(self.conflicts[b] & mask for b in bits(mask & self._restricted))
            and all(not (mask & p) or mask & q for p, q in self.needs)
            and (not self.required or satisfies(self.base, self.render(mask), self.required))
        )

    def close(self, mask: int) -> int:
        """One dependency-guided proposal. Keep the unclosed option too."""
        pending = mask
        while pending:
            more = 0
            for b in bits(pending):
                more |= self.hints.get(b, 0)
            for p, q in self.needs:
                if mask & p and not mask & q:
                    more |= q
            pending = more & ~mask
            mask |= pending
        return mask

    def overlay(self, left: int, right: int) -> int:
        for b in bits(right):
            left &= ~self.conflicts[b]
        return left | right

    def render(self, mask: int) -> Tree:
        if mask & ~self.full or any(
            self.conflicts[b] & mask for b in bits(mask & self._restricted)
        ):
            raise ValueError("conflicting edits")
        result = self.base.copy()
        for path, selected in self.paths.items():
            if not (mask & selected):
                continue
            old = self.base[path] or ""
            pos, pieces = 0, []
            # Synthetic alternatives are appended to the bit vocabulary.
            # Always render in source order, including later independent edits.
            ordered = sorted(bits(selected & mask), key=lambda b: self.items[b].key())
            for bit in ordered:
                edit = self.items[bit]
                if edit.file:
                    result[path] = edit.text
                    break
                pieces.extend([old[pos : edit.start], edit.text])
                pos = edit.end
            else:
                result[path] = "".join(pieces) + old[pos:]
        return result

    def enumerate(self, limit: int):
        """Enumerate conflict-free subsets, stopping at the first omitted mask."""
        stack = [(0, self.full)]
        count = 0
        visits = 0
        while stack:
            mask, rest = stack.pop()
            visits += 1
            if visits > 64 * limit + 4096:
                return False
            if any(mask & p and not (mask | rest) & q for p, q in self.needs):
                continue
            if not rest:
                if self.required and not self.valid(mask):
                    continue
                if count >= limit:
                    return False
                yield mask
                count += 1
                continue
            b = rest & -rest
            stack.append((mask | b, (rest ^ b) & ~self.conflicts[b]))
            stack.append((mask, rest ^ b))
        return True

    def universe(self, limit=4096):
        it = self.enumerate(limit)
        found = []
        try:
            while True:
                found.append(next(it))
        except StopIteration as end:
            return found, end.value
