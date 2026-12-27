"""Compare the structural and profiled orders on a fixed set of changed lines."""

import difflib
import re

from mosaic.analogy import sites


def pairs(old, current):
    if not old or not current or old == current:
        return
    changed = set()
    before = re.split(r"\r\n?|\n", old)
    after = re.split(r"\r\n?|\n", current)
    for tag, _, _, start, end in difflib.SequenceMatcher(
        None, before, after, autojunk=False
    ).get_opcodes():
        if tag != "equal":
            changed.update(range(start + 1, end + 1))
    yield from sites(current, changed)


def proposals(base, tree, *, profile=None, passed=0, gain=0, uncovered=0):
    ranked = []
    for path in sorted(tree):
        if not path.endswith(".py"):
            continue
        hits = profile.get(path, {}) if profile is not None else {}
        for source, dest in pairs(base[path], tree[path]):
            good, bad = 0, 0
            if profile is not None:
                left = hits.get(str(source.line), 0)
                right = hits.get(str(dest.line), 0)
                good, bad = left & gain, right & uncovered
                if not good or not bad or left & ~passed or right & passed:
                    continue
            order = (
                -(good | bad).bit_count(),
                abs(source.line - dest.line),
                path,
                source.start,
                dest.start,
            )
            why = {
                "path": path,
                "source": source.line,
                "destination": dest.line,
                "support": good,
                "missing": bad,
            }
            ranked.append((order, source, dest, why))
    for order, source, dest, why in sorted(ranked, key=lambda item: item[0]):
        path = why["path"]
        raw = tree[path].encode()
        changed = raw[: dest.start] + source.expression + raw[dest.stop :]
        yield {**tree, path: changed.decode()}, why
