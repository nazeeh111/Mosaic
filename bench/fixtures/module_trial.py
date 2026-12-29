"""Execute reviewed local function variants against the stored public examples."""

import ast
import collections.abc
import datetime
import itertools
import json
import sys
from pathlib import Path


def stable(value):
    if isinstance(value, (datetime.date, datetime.timedelta)):
        return repr(value)
    if isinstance(value, tuple):
        return {"tuple": [stable(x) for x in value]}
    if isinstance(value, list):
        return list(map(stable, value))
    return value


def measure(name, item):
    env = {
        "datetime": datetime,
        "collections": collections,
        "deque": collections.deque,
        "islice": itertools.islice,
        "chain": itertools.chain,
        **ast.literal_eval(item["env"]),
    }
    filename = name + ".py"
    # This fixture runs only the reviewed upstream kernels and their controlled toggles.
    exec(compile(Path(filename).read_bytes(), filename, "exec"), env)  # noqa: S102
    fn = env[item["fn"]]
    verdicts = []
    for raw, expected in item["samples"]:
        args = ast.literal_eval(raw)
        try:
            value = fn(*args)
            if isinstance(value, collections.abc.Iterator):
                value = tuple(value)
            result = ("value", value)
        except (
            ArithmeticError,
            TypeError,
            IndexError,
            ValueError,
            KeyError,
            AttributeError,
        ) as exc:
            result = ("error", type(exc).__name__)
        verdicts.append(stable(result) == expected)
    return verdicts


def main():
    mode = sys.argv[1]
    data = json.loads(Path("examples.json").read_bytes())
    if mode in data:
        return int(not all(measure(mode, data[mode])))
    if mode not in ("joint", "batch"):
        raise ValueError("unknown request")
    rows = {
        name: measure(name, item if mode == "batch" else {**item, "samples": item["samples"][:1]})
        for name, item in data.items()
    }
    joint = all(v[0] for v in rows.values())
    if mode == "joint":
        return int(not joint)
    print(json.dumps({"joint": joint, **{n: all(v) for n, v in rows.items()}}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
