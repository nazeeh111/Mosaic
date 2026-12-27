"""Measure observable retained edits in public 2026 failures, without running their code."""

from __future__ import annotations

import json
import re
import tarfile
from pathlib import Path

from mosaic.adapters import _mini
from mosaic.edits import Space
from mosaic.workspace import digest

from .sources import DATA, apply, source
from .traces import MANIFEST, PUBLIC

SCREEN = Path(__file__).with_name("screen.json")
ROOTS = (
    "django/utils/",
    "django/core/",
    "django/db/backends/",
    "django/template/",
    "sympy/printing/",
    "sympy/sets/",
    "sympy/core/",
    "requests/",
    "src/_pytest/",
)


def files(text):
    return re.findall(r"^\+\+\+ b/([^\n]+)", text, re.MULTILINE)


def pool(lock, instance, entry, patch):
    case = instance.rsplit("-", 1)[-1]
    path = DATA / "new" / f"{case}.traj.json"
    src = source(f"{PUBLIC}/trajs/{instance}.traj.json", entry["trace"], path)
    names = files(patch)
    events, summary = _mini(json.loads(src), names)
    variants = {}
    for label, raw in events:
        if raw and set(files(raw)) <= set(names) and len(raw) <= 12000:
            variants.setdefault(digest(raw), raw)
    if digest(patch) not in variants:
        raise ValueError("missing published terminal state")
    out = {
        "events": len(events),
        "variants": len(variants),
        "api_calls": summary["api_calls"],
        "observed_span": summary["observed_span"],
    }
    if len(variants) == 1:
        return out
    meta = lock["revisions"][case]
    url = f"https://codeload.github.com/{meta['repo']}/tar.gz/{meta['base']}"
    archive = DATA / "upstream" / f"{case}.tar.gz"
    source(url, meta["archive"], archive)
    base = {}
    with tarfile.open(archive) as tar:
        for member in tar:
            q = Path(*Path(member.name).parts[1:]).as_posix()
            if member.isfile() and q in names:
                base[q] = tar.extractfile(member).read().decode()
    if sorted(base) != sorted(names):
        raise ValueError("base mismatch")
    trees = [apply(base, raw) for raw in variants.values()]
    s = Space(base, trees)
    universe, complete = s.universe()
    emitted = {digest(t) for t in [base, *trees]}
    novel = {digest(s.render(m)) for m in universe} - emitted
    return {
        **out,
        "abandoned_trees": len(emitted) - 2,
        "derived": len(s.recipes),
        "edits": len(s.items),
        "additional_trees": len(novel),
        "enumerated": complete,
    }


def main():
    lock = json.loads(SCREEN.read_text())
    entries = lock["traces"]
    preds = json.loads(MANIFEST.read_text())
    data = source(f"{PUBLIC}/all_preds.jsonl", preds["predictions"], DATA / "new.jsonl")
    result_url = lock["outcomes"]["url"]
    records = json.loads(
        source(
            result_url,
            lock["outcomes"]["sha256"],
            DATA / "modern" / "20260901_mini-v2.4.2_gemini-3-5-flash.json",
        )
    )
    out = {}
    for line in data.split(b"\n"):
        if not line:
            continue
        row = json.loads(line)
        name = row["instance_id"]
        patch = row["model_patch"] or ""
        paths = files(patch)
        if name not in records or records[name]["resolved"] or not patch or len(patch) > 10000:
            continue
        if 1 <= len(paths) <= 3 and all(p.startswith(ROOTS) for p in paths):
            out[name] = pool(lock, name, entries[name], patch)
            if out[name]["variants"] > 1:
                print(name, out[name], flush=True)
    if out.keys() != entries.keys():
        raise ValueError("pool changed")
    (DATA / "screen.json").write_text(json.dumps(out, indent=2) + "\n")
    print("Screened", len(out), "unresolved traces")


if __name__ == "__main__":
    main()
