"""Build pytz name tables with its own pinned generator and the host's time-zone data."""

from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path

from .deps import main as stage
from .evidence import ROOT, read, require, sha
from .native import python
from .sources import DATA


def build(dest):
    zones = Path("/usr/share/zoneinfo")
    zi = zones / "tzdata.zi"
    require(
        zi.is_file() and (zones / "zone.tab").is_file(), "need a complete system time-zone database"
    )
    # The compiled database is the one used by the benchmark. Supply its
    # aliases as well, in place of aliases from a different tzdb release.
    links = {}
    for line in zi.read_text().splitlines():
        fields = line.split()
        if fields and fields[0] in ("L", "Link"):
            links[fields[2]] = fields[1]
    require(links and "US/Eastern" in links, "unrecognized time-zone links")
    source = DATA / "pkgs/pytz.tar.gz"
    require(
        sha(source.read_bytes()) == read(ROOT / "deps.json")["pytz"]["sha256"],
        "different pytz source",
    )
    with tempfile.TemporaryDirectory() as tmp:
        script = Path(tmp) / "gen_tzinfo.py"
        with tarfile.open(source) as tar:
            script.write_bytes(tar.extractfile("pytz-release_2025.2/gen_tzinfo.py").read())
        spec = importlib.util.spec_from_file_location("generate_pytz_tables", script)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.zoneinfo = str(zones)
        module.links = lambda: links
        module.add_allzones(dest / "pytz" / "__init__.py")


def main():
    stage()
    folder = DATA / "alignment"
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temp:
        dest = Path(temp) / "deps"
        for dependency in ("pytz", "sqlparse", "asgiref"):
            shutil.copytree(
                DATA / "deps" / dependency,
                dest / dependency,
                ignore=shutil.ignore_patterns("__pycache__"),
            )
        build(dest)
        subprocess.run(
            [
                python("11138"),
                "-IB",
                "-c",
                (
                    "import sys,datetime as d; sys.path.insert(0,sys.argv[1]); import pytz; "
                    "assert len(pytz.all_timezones)>400; "
                    "print(len(pytz.all_timezones),len(pytz.common_timezones)); "
                    "assert pytz.timezone('Europe/Paris').localize(d.datetime(2017,7,6)).utcoffset()==d.timedelta(hours=2)"
                ),
                str(dest),
            ],
            env={"PYTZ_TZDATADIR": "/usr/share/zoneinfo", "PATH": os.defpath},
            check=True,
        )
        target = folder / "deps"
        for item in dest.rglob("*"):
            if item.is_file():
                saved = target / item.relative_to(dest)
                if not saved.exists():
                    saved.parent.mkdir(parents=True, exist_ok=True)
                    with saved.open("xb") as out:
                        out.write(item.read_bytes())
                require(item.read_bytes() == saved.read_bytes(), "dependency drift")
        print("table", sha((target / "pytz" / "__init__.py").read_bytes()))
        print("system", sha(Path("/usr/share/zoneinfo/tzdata.zi").read_bytes()))


if __name__ == "__main__":
    main()
