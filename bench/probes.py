"""Fast public checks for archived issues. Run in a fresh interpreter per tree.

No access to reference patches or grader data. This file supports Python 3.9
for the historic repositories. A named obligation includes importing its API.
"""

import json
import sys
from contextlib import redirect_stdout
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

if __package__:
    from . import expansion_checks
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import expansion_checks

NAMES = {
    **expansion_checks.NAMES,
    "14631": ["disabled", "precision", "clean", "change", "ordinary", "required"],
    "12406": ["required", "radio-class", "blank", "select", "optional-select"],
    "14248": ["str", "str-product", "pretty", "pretty-product", "latex", "latex-product", "sum"],
    "16597": ["finite", "infinite", "integer", "not-odd", "unknown", "odd"],
    "13798": ["custom", "thin-space", "times", "plain"],
    "15875": ["unknown", "nonzero", "cancellation", "real"],
    "18211": ["fallback", "linear", "finite"],
    "14315": ["inherit-empty", "inherit-none", "override", "omit-pg", "pg-options"],
    "19783": ["left-unit", "right-unit", "plain-product", "adjoint-square"],
    "10999": ["mm:ss", "h:mm:ss", "positive", "mixed-sign"],
    "11206": ["tiny", "tiny-comma", "unbounded", "ordinary"],
    "14531": ["equality", "limit", "power", "default"],
    "17139": ["imaginary", "nonreal", "real", "negative"],
    "17655": ["left-2d", "left-3d", "right", "negative"],
    "1142": ["get", "head", "payload", "empty-post"],
    "1921": ["session-none", "request-none", "overrides", "preserve"],
    "5414": ["leading-dot", "star", "ordinary", "subdomain"],
}


def django_setup(use_tz=False):
    import django
    from django.conf import settings

    settings.configure(
        DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
        USE_TZ=use_tz,
        USE_L10N=False,
        SECRET_KEY="fixture",
        LANGUAGE_CODE="en-us",
        TIME_ZONE="UTC",
        INSTALLED_APPS=[],
    )
    django.setup()


def checks(case):
    if case in expansion_checks.FACTORIES:
        if case in {"12262", "14534", "15103", "16429", "16667"}:
            django_setup(case == "16429")
        return expansion_checks.FACTORIES[case]()
    if case in {"14315", "10999", "11206", "14631", "12406"}:
        django_setup()
    if case == "14631":
        from datetime import datetime

        from django import forms
        from django.forms.boundfield import BoundField

        def disabled():
            values = iter(("visible", "changed"))

            class Form(forms.Form):
                title = forms.CharField(disabled=True, initial=lambda: next(values))

            form = Form({})
            original = form["title"].initial
            return form.is_valid() and form.cleaned_data["title"] == original == "visible"

        def precision():
            class Form(forms.Form):
                at = forms.DateTimeField(
                    disabled=True,
                    initial=datetime(2024, 1, 3, 12, 0, 9, 4782),  # noqa: DTZ001 - USE_TZ=False
                )

            form = Form({})
            return form.is_valid() and form.cleaned_data["at"] == form["at"].initial

        class Alternate(BoundField):
            @property
            def data(self):
                return "custom"

        class Field(forms.CharField):
            def get_bound_field(self, form, field_name):
                return Alternate(form, self, field_name)

        class Custom(forms.Form):
            title = Field(initial="custom")

        class Ordinary(forms.Form):
            title = forms.CharField(initial="initial")

        def clean():
            form = Custom({"title": "raw"})
            return form.is_valid() and form.cleaned_data["title"] == "custom"

        return [
            disabled,
            precision,
            clean,
            lambda: Custom({"title": "raw"}).changed_data == [],
            lambda: Ordinary({"title": "changed"}).changed_data == ["title"],
            lambda: not Ordinary({}).is_valid(),
        ]
    if case == "12406":
        from django import forms
        from django.db import models

        class Team(models.Model):
            class Meta:
                app_label = "match"

        class Player(models.Model):
            home = models.ForeignKey(Team, on_delete=models.CASCADE, blank=False)
            away = models.ForeignKey(Team, on_delete=models.CASCADE, blank=True)

            class Meta:
                app_label = "match"

        def blanks(name, widget):
            cls = forms.modelform_factory(Player, fields=[name], widgets={name: widget})
            field = cls().fields[name]
            field.queryset = Team.objects.none()
            return [str(v) for v, _ in field.choices if str(v) == ""]

        return [
            lambda: not blanks("home", forms.RadioSelect()),
            lambda: not blanks("home", forms.RadioSelect),
            lambda: blanks("away", forms.RadioSelect()) == [""],
            lambda: blanks("home", forms.Select()) == [""],
            lambda: blanks("away", forms.Select()) == [""],
        ]
    if case == "14248":
        import re

        from sympy import MatrixSymbol, latex, pretty

        x = MatrixSymbol("X", 3, 3)
        y = MatrixSymbol("Y", 3, 3)

        def minus(printer, product):
            expr = x - x * y - y if product else x - y
            text = re.sub(r"[\s*⋅·]", "", printer(expr))
            parts = re.findall(r"[+-]?[XY]+", text)
            expected = ["X", "-Y"] + (["-XY"] if product else [])
            return "".join(parts) == text and sorted(p.lstrip("+") for p in parts) == sorted(
                expected
            )

        return [
            lambda: minus(str, False),
            lambda: minus(str, True),
            lambda: minus(pretty, False),
            lambda: minus(pretty, True),
            lambda: minus(latex, False),
            lambda: minus(latex, True),
            lambda: str(x + y).replace(" ", "") in ("X+Y", "Y+X"),
        ]
    if case == "16597":
        from sympy import Symbol

        k = Symbol("k", even=True)
        unknown = Symbol("t")
        return [
            lambda: k.is_finite is True,
            lambda: k.is_infinite is False,
            lambda: k.is_integer is True,
            lambda: k.is_odd is False,
            lambda: unknown.is_finite is None,
            lambda: Symbol("h", odd=True).is_finite is True,
        ]
    if case == "14315":
        from django.db.backends.base.client import BaseDatabaseClient
        from django.db.backends.postgresql.client import DatabaseClient

        def launch(values):
            client = BaseDatabaseClient(SimpleNamespace(settings_dict={}))
            with (
                patch.dict("os.environ", {"EXISTING": "value"}, clear=True),
                patch.object(client, "settings_to_cmd_args_env", return_value=(["db"], values)),
                patch("subprocess.run") as run,
            ):
                client.runshell(["-v"])
                assert run.call_count == 1 and run.call_args.kwargs.get("check")
                return run.call_args.kwargs["env"]

        def pg(extra):
            return DatabaseClient.settings_to_cmd_args_env({"NAME": "local", **extra}, ["-V"])

        return [
            lambda: launch({}) is None,
            lambda: launch(None) is None,
            lambda: launch({"F": "1"}) == {"F": "1", "EXISTING": "value"},
            lambda: pg({}) == (["psql", "local", "-V"], None),
            lambda: (
                pg({"PASSWORD": "p", "OPTIONS": {"sslmode": "require"}})[1]
                == {"PGPASSWORD": "p", "PGSSLMODE": "require"}
            ),
        ]
    if case == "13798":
        from sympy import latex, symbols

        a, b = symbols("a b")
        return [
            lambda: latex(a * b, mul_symbol="::") == "a::b",
            lambda: latex(a * b, mul_symbol=r"\,") == r"a\,b",
            lambda: latex(a * b, mul_symbol="times") == r"a \times b",
            lambda: latex(a * b) == "a b",
        ]
    if case == "15875":
        from sympy import I, Integer, Symbol

        x = Symbol("x", real=True)
        return [
            lambda: ((1 + I) ** 2 - 2 * I).is_zero is not False,
            lambda: (Integer(3) + I).is_zero is False,
            lambda: (I + x - I - x).is_zero is True,
            lambda: (x + 2).is_zero is None,
        ]
    if case == "18211":
        from sympy import Eq, FiniteSet, Symbol, cos, sin
        from sympy.sets.conditionset import ConditionSet

        t = Symbol("t")
        return [
            lambda: isinstance(Eq(t * cos(t), 5 * sin(t)).as_set(), ConditionSet),
            lambda: Eq(t * 2, 4).as_set() == FiniteSet(2),
            lambda: Eq(t**2, 9).as_set() == FiniteSet(-3, 3),
        ]
    if case == "19783":
        from sympy import Mul
        from sympy.physics.quantum import Dagger, IdentityOperator, Operator

        a, b = Operator("x"), Operator("y")
        unit = IdentityOperator()
        return [
            lambda: unit * Dagger(a) == Dagger(a),
            lambda: Dagger(b) * unit == Dagger(b),
            lambda: Dagger(a) * b == Mul(Dagger(a), b),
            lambda: Dagger(a) * Dagger(a) == Dagger(a) ** 2,
        ]
    if case == "10999":
        from django.utils.dateparse import parse_duration as parse

        return [
            lambda: parse("-02:03") == timedelta(seconds=-123),
            lambda: parse("-2:03:04") == timedelta(seconds=-7384),
            lambda: parse("2:03:04") == timedelta(seconds=7384),
            lambda: parse("-02:-03") is None,
        ]
    if case == "11206":
        from django.utils.numberformat import format as fmt

        return [
            lambda: fmt(Decimal("1e-350"), ".", 4) == "0.0000",
            lambda: fmt(Decimal("3e-240"), ",", 2) == "0,00",
            lambda: "e" in fmt(Decimal("1e+230"), ".", 2),
            lambda: fmt(Decimal("5.36"), ".", 1) == "5.3",
        ]
    if case == "14531":
        from sympy import Eq, Limit, Rational, Symbol, sstr

        x = Symbol("z")
        q = Rational(5, 7)

        def show(v):
            return sstr(v, sympy_integers=True)

        return [
            lambda: "S(5)/7" in show(Eq(x, q)),
            lambda: "S(5)/7" in show(Limit(x, x, q)),
            lambda: "S(5)/7" in show(x**q),
            lambda: sstr(Eq(x, q)) == "Eq(z, 5/7)",
        ]
    if case == "17139":
        from sympy import I, Symbol, cos, simplify, sin

        x = Symbol("y")
        return [
            lambda: simplify(sin(x) ** I) == sin(x) ** I,
            lambda: simplify(cos(x) ** (4 - I)) == cos(x) ** (4 - I),
            lambda: simplify(cos(x) ** 2 + sin(x) ** 2) == 1,
            lambda: simplify(cos(x) ** (-2)) == cos(x) ** (-2),
        ]
    if case == "17655":
        from sympy import Point, Point3D

        a, b = Point(1, 2), Point3D(1, 2, 3)
        return [
            lambda: 2 * a == Point(2, 4),
            lambda: 3 * b == Point3D(3, 6, 9),
            lambda: a * 3 == Point(3, 6),
            lambda: -2 * b == Point3D(-2, -4, -6),
        ]
    import requests

    url = "http://example.org/items"
    if case == "1142":

        def size(method, body=None):
            params = {} if body is None else {"data": body}
            return requests.Request(method, url, **params).prepare().headers.get("Content-Length")

        return [
            lambda: size("GET") is None,
            lambda: size("HEAD") is None,
            lambda: size("POST", "abc") == "3",
            lambda: size("POST") == "0",
        ]
    if case == "1921":

        def prepare(session, override):
            client = requests.Session()
            client.headers["X-Custom"] = session
            req = requests.Request("GET", url, headers=override)
            return client.prepare_request(req).headers.get("X-Custom", "missing")

        return [
            lambda: prepare(None, {}) == "missing",
            lambda: prepare("a", {"X-Custom": None}) == "missing",
            lambda: prepare("a", {"X-Custom": "b"}) == "b",
            lambda: prepare("a", {}) == "a",
        ]
    if case == "5414":

        def valid(addr):
            try:
                requests.Request("GET", "https://" + addr + "/").prepare()
            except requests.exceptions.InvalidURL:
                return False
            return True

        return [
            lambda: not valid(".server.org"),
            lambda: not valid("*server.org"),
            lambda: valid("server.org"),
            lambda: valid("a.server.org"),
        ]
    raise ValueError(case)


def main():
    case, root, deps = sys.argv[1:]
    sys.path[:0] = [str(Path(root).resolve()), str(Path(deps).resolve())]
    errors = {}
    passed = {}
    try:
        with redirect_stdout(sys.stderr):
            tests = checks(case)
    except Exception as exc:  # noqa: BLE001 - a failing API is a measured outcome
        print(
            json.dumps(
                {
                    "checks": dict.fromkeys(NAMES[case], False),
                    "errors": {"load": type(exc).__name__ + ": " + str(exc)[:150]},
                }
            )
        )
        return
    assert len(tests) == len(NAMES[case])
    for name, test in zip(NAMES[case], tests):
        try:
            with redirect_stdout(sys.stderr):
                passed[name] = bool(test())
        except Exception as exc:  # noqa: BLE001 - a failing API is a measured outcome
            passed[name] = False
            errors[name] = type(exc).__name__ + ": " + str(exc)[:150]
    print(json.dumps({"checks": passed, "errors": errors}))


if __name__ == "__main__":
    main()
