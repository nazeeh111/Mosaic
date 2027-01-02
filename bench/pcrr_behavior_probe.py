"""Compare new behaviors after the primary study. No answers or patches belong here."""

from __future__ import annotations

import contextlib
import itertools
import json
import os
import sys
from collections import namedtuple
from pathlib import Path
from types import GeneratorType, SimpleNamespace


def sample(output, group, specification, fn, *args):
    name = json.dumps([group, *specification], separators=(",", ":"))
    if name in output:
        raise ValueError("duplicate call")
    try:
        value = fn(*args)
    except Exception as exc:  # noqa: BLE001 - classify each result without disclosing values
        output[name] = {"raises": type(exc).__name__}
    else:
        output[name] = {"returns": value}


def admin(result):
    from django.contrib.admin.options import ModelAdmin

    class Inline:
        max_num = 5

        def __init__(self, model, site):
            self.model, self.site = model, site

        def has_view_or_change_permission(self, request, obj=None):
            return request.view

        def has_add_permission(self, request, obj=None):
            return request.add

        def has_delete_permission(self, request, obj=None):
            return request.delete

    class More(Inline):
        pass

    class Custom(ModelAdmin):
        def get_inlines(self, request, obj=None):
            return [More] if obj is not None else [Inline]

    class Extend(ModelAdmin):
        def get_inlines(self, request, obj=None):
            return [*super().get_inlines(request, obj), More]

    def inspect(cls, classes, request, obj, direct):
        instance = object.__new__(cls)
        instance.model = instance.admin_site = None
        instance.inlines = list(classes)
        if direct:
            return [c.__name__ for c in instance.get_inlines(request, obj)]
        return [[type(v).__name__, v.max_num] for v in instance.get_inline_instances(request, obj)]

    permissions = [None] + [
        SimpleNamespace(view=v, add=a, delete=d)
        for v, a, d in itertools.product((False, True), repeat=3)
    ]
    for cls, count, (n, req), edit, direct in itertools.product(
        (ModelAdmin, Custom, Extend), range(3), enumerate(permissions), (0, 1), (0, 1)
    ):
        sample(
            result,
            "getter" if direct else "instances",
            (cls.__name__, count, n, edit),
            inspect,
            cls,
            (Inline, More)[:count],
            req,
            object() if edit else None,
            direct,
        )


def resolution(result):
    from django.db.models.sql.query import Query

    class Vector(tuple):
        pass

    class Mutable(list):
        pass

    class Atom:
        def __init__(self, n):
            self.n = n

        def resolve_expression(self, query, reuse=None, allow_joins=True):
            return self.n + int(allow_joins)

    groups = (list, tuple, Vector, Mutable)
    records = tuple(namedtuple(f"Record{i}", [f"n{n}" for n in range(i)]) for i in range(4))

    def make(factory, items):
        return factory(items) if factory in groups else factory(*items)

    def pack(x):
        # The unmodified one-field record can accept a generator as a value.
        # Record its type without consuming the lazy result.
        if isinstance(x, GeneratorType):
            return {"unresolved": "generator"}
        if isinstance(x, (list, tuple)):
            return [type(x).__name__, [pack(v) for v in x]]
        return x

    def resolve(outer, inner, width, depth, joins):
        items = [Atom(j) for j in range(width)]
        if inner:
            items = [make(inner, [value] * depth) for value in items]
        return pack(Query(None).resolve_lookup_value(make(outer, items), None, joins))

    for width, joins in itertools.product(range(4), (False, True)):
        for outer in (*groups, records[width]):
            for depth in range(3):
                for inner in [None] if not depth else [*groups, records[depth]]:
                    names = [outer.__name__, inner.__name__ if inner else "-", width, depth, joins]
                    group = (
                        "inherited"
                        if outer in (Mutable, Vector) or inner in (Mutable, Vector)
                        else "standard"
                    )
                    sample(result, group, names, resolve, outer, inner, width, depth, joins)


def combinations(result):
    from django.db import connection, models

    class First(models.Model):
        rank = models.IntegerField()
        code = models.IntegerField()
        private_a = models.IntegerField()

        class Meta:
            app_label = "example"

    class Second(models.Model):
        code = models.IntegerField()
        rank = models.IntegerField()
        private_b = models.IntegerField()

        class Meta:
            app_label = "example"

    with connection.schema_editor() as schema:
        for cls in (First, Second):
            schema.create_model(cls)
    for i in range(3):
        First.objects.create(rank=i, code=3 - i, private_a=i % 2)
        Second.objects.create(rank=i + 1, code=4 - i, private_b=2 - i)

    def project(qs, projection):
        if projection == "full":
            return qs
        if projection == "flat":
            return qs.values_list("rank", flat=True)
        if projection == "both":
            return qs.values("rank", "code")
        if projection == "alias":
            return qs.annotate(label=models.F("rank")).values("label")
        if projection == "private":
            return qs.values("private_a" if qs.model is First else "private_b")
        return qs.values(projection)

    def encode(row):
        if isinstance(row, models.Model):
            return [type(row).__name__, row.pk, row.rank, row.code]
        return row

    def run(cls, operation, x, y, z):
        a = project(First.objects.all(), x)
        b = project(cls.objects.all(), y)
        query = project(getattr(a, operation)(b), z)
        return sorted([encode(row) for row in query], key=lambda r: json.dumps(r, sort_keys=True))

    columns = ("full", "code", "rank", "flat", "both", "alias", "private")
    for cls, op, x, y, z in itertools.product(
        (First, Second), ("union", "intersection", "difference"), columns, columns, columns[:5]
    ):
        sample(
            result, "same" if cls is First else "different", (op, x, y, z), run, cls, op, x, y, z
        )


def main(req):
    sys.path[:0] = [str(Path.cwd()), req["dependencies"]]
    os.environ["PYTZ_TZDATADIR"] = "/usr/share/zoneinfo"
    import django
    from django.conf import settings

    apps = (
        ["django.contrib.contenttypes", "django.contrib.auth", "django.contrib.admin"]
        if req["id"] == "11095"
        else []
    )
    settings.configure(
        SECRET_KEY="local",
        USE_TZ=False,
        USE_I18N=False,
        INSTALLED_APPS=apps,
        DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
    )
    django.setup()
    output = {}
    {"11095": admin, "11490": combinations, "13590": resolution}[req["id"]](output)
    p = req["path"]
    actual = sys.modules[p.removesuffix(".py").replace("/", ".")].__file__
    if Path(actual).resolve() != Path(p).resolve():
        raise ValueError("source mismatch")
    return output


if __name__ == "__main__":
    if not sys.flags.isolated or sys.flags.optimize:
        raise RuntimeError("run in isolation with checks enabled")
    with contextlib.redirect_stdout(sys.stderr):
        values = main(json.load(sys.stdin))
    print(json.dumps(values, sort_keys=True, allow_nan=False))
