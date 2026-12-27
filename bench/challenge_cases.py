"""Observation generator for explicit reference comparisons, separate from the search."""

import itertools
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


def django():
    from django.conf import settings

    settings.configure(SECRET_KEY="offline", USE_TZ=False, TIME_ZONE="UTC")
    from django.db.backends.base.client import BaseDatabaseClient
    from django.db.backends.postgresql.client import DatabaseClient

    fake = BaseDatabaseClient(SimpleNamespace(settings_dict={}))
    for source, given in itertools.product(
        [{}, {"HOME": "a", "PATH": "."}, {"A": "x", "B": "y"}],
        [None, {}, {"A": "a"}, {"PATH": "custom", "HOME": "test"}],
    ):

        def invoke(source=source, given=given):
            with (
                patch.dict("os.environ", source, clear=True),
                patch.object(fake, "settings_to_cmd_args_env", return_value=(["dbshell"], given)),
                patch("subprocess.run") as call,
            ):
                fake.runshell(["--"])
                return [call.call_count, call.call_args.args, call.call_args.kwargs]

        yield "inherit", invoke

    names = ("service", "sslmode", "sslrootcert", "sslcert", "sslkey", "passfile")
    for mask in range(128):
        for p in ("", "test", None):

            def args(mask=mask, p=p):
                options = {k: "sample" for i, k in enumerate(names) if mask & (2 << i)}
                conn = {
                    "NAME": "db",
                    "USER": "reader",
                    "HOST": "local",
                    "PORT": 6543,
                    "OPTIONS": options,
                    "PASSWORD": p if not mask & 1 else "example",
                }
                return DatabaseClient.settings_to_cmd_args_env(conn, ["--help"])

            yield "options", args


def sympy():
    from sympy import I, Integer, Symbol, latex, srepr
    from sympy.physics.quantum import Dagger, IdentityOperator, Operator
    from sympy.physics.quantum.operator import HermitianOperator, UnitaryOperator

    a, b = Operator("A"), Operator("B")
    h, u = HermitianOperator("H"), UnitaryOperator("U")
    x = Symbol("x", real=True)
    non = Symbol("n", commutative=False)
    factors = [
        a,
        b,
        h,
        u,
        Dagger(a),
        Dagger(b),
        Dagger(a * b),
        Dagger(a + b),
        Dagger(non),
        non,
        x,
        Integer(0),
        Integer(2),
        I,
        2 * a,
        -b,
        x * a,
        a * b,
        a + b,
    ]
    for j in [IdentityOperator(), IdentityOperator(3)]:
        for item in factors:
            yield "left", lambda j=j, item=item: j * item
            yield "right", lambda j=j, item=item: item * j
            yield "chain", lambda j=j, item=item: Dagger(a) * j * item
            yield "sandwich", lambda j=j, item=item: j * (item * j)
            yield "adjoint", lambda j=j, item=item: Dagger(item * j)
    for first, second in itertools.product([Dagger(a), Dagger(b), Dagger(non)], factors):
        yield "generic", lambda first=first, second=second: first * second
    for item in factors:
        yield "render", lambda item=item: [str(item), srepr(item), latex(item)]


def main():
    case, repo, deps = sys.argv[1:]
    sys.path[:0] = [str(Path(repo).resolve()), str(Path(deps).resolve())]
    render = str
    if case == "19783":
        from sympy import srepr

        render = srepr
    rows = []
    for name, fn in django() if case == "14315" else sympy():
        try:
            value = fn()
            if case == "19783" and name != "render":
                value = [render(value), str(value)]
            rows.append([name, "value", value])
        except Exception as exc:  # noqa: BLE001 - errors are compared explicitly
            rows.append([name, "error", type(exc).__name__])
    print(json.dumps(rows, sort_keys=True))


if __name__ == "__main__":
    main()
