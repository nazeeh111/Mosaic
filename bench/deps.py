"""Stage versioned source dependencies for the narrow native compatibility tests.

This does not run setup scripts or install into any interpreter. Never use
this minimal source layer as a system package installation.
"""

from __future__ import annotations

import json
import tarfile
from pathlib import Path

from .sources import DATA, source


def main():
    manifest = json.loads(Path(__file__).with_suffix(".json").read_text())
    for name, item in manifest.items():
        url = f"https://codeload.github.com/{item['repo']}/tar.gz/refs/tags/{item['tag']}"
        archive = DATA / "pkgs" / f"{name}.tar.gz"
        source(url, item["sha256"], archive)
        prefix = Path(item["path"])
        count = 0
        with tarfile.open(archive) as tar:
            for member in tar:
                path = Path(*Path(member.name).parts[1:])
                if not member.isfile() or path.is_absolute() or ".." in path.parts:
                    continue
                if not path.is_relative_to(prefix) or path.name.startswith(".env"):
                    continue
                target = DATA / "deps" / path.relative_to(prefix.parent)
                cursor = target
                while cursor != DATA:
                    if cursor.is_symlink():
                        raise ValueError("symlink in dependency path")
                    cursor = cursor.parent
                payload = tar.extractfile(member).read()
                if not target.exists():
                    target.parent.mkdir(exist_ok=True, parents=True)
                    target.write_bytes(payload)
                if target.read_bytes() != payload:
                    raise ValueError(f"dependency drift at {target}")
                count += 1
        if not count:
            raise ValueError(f"missing source for {name}")
        print(name, item["tag"], count, flush=True)


if __name__ == "__main__":
    main()
