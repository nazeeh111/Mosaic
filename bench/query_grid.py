"""Extra SQLite examples for Django 13406. Runs inside a reviewed source checkout."""

import itertools
import json
import pickle
import sys
from pathlib import Path


def cases():
    from django.db import connection
    from django.db.models import F
    from queryset_pickle.models import Group

    with connection.schema_editor() as schema:
        schema.create_model(Group)
    for name in ("green", "", "green", "café"):
        Group.objects.create(name=name)
    shapes = {
        "objects": lambda qs: qs,
        "all": lambda qs: qs.values(),
        "single": lambda qs: qs.values("name"),
        "pair": lambda qs: qs.values("name", "id"),
        "alias": lambda qs: qs.values(label=F("name")),
        "list": lambda qs: qs.values_list(),
        "tuple": lambda qs: qs.values_list("name"),
        "flat": lambda qs: qs.values_list("name", flat=True),
        "named": lambda qs: qs.values_list("name", named=True),
        "named-pair": lambda qs: qs.values_list("name", "id", named=True),
    }
    operations = {
        "original": lambda qs: qs,
        "clone": lambda qs: qs.all(),
        "slice": lambda qs: qs[:1],
        "annotate": lambda qs: qs.annotate(marker=F("id")),
        "distinct": lambda qs: qs.distinct(),
    }
    filters = {"four": {}, "two": {"name": "green"}, "none": {"id__lt": 0}}

    def encode(row):
        if isinstance(row, Group):
            return ["model", row.pk, row.name]
        if isinstance(row, dict):
            return ["mapping", list(row.items())]
        if isinstance(row, tuple):
            return ["tuple", getattr(row, "_fields", None), list(row)]
        return ["scalar", row]

    for shape, operation, n, via in itertools.product(
        shapes, operations, filters, ("direct", "whole", "query")
    ):
        key = f"{shape}/{operation}/{n}/{via}"
        try:
            original = Group.objects.filter(**filters[n]).order_by("id")
            qs = operations[operation](shapes[shape](original))
            # Only deserialize data produced in this same isolated invocation.
            if via == "whole":
                qs = pickle.loads(pickle.dumps(qs))
            elif via == "query":
                restored = Group.objects.all()
                restored.query = pickle.loads(pickle.dumps(qs.query))
                qs = restored
            result = [encode(row) for row in qs]
        except (
            AttributeError,
            IndexError,
            KeyError,
            TypeError,
            ValueError,
            pickle.PickleError,
        ) as exc:
            result = {"exception": type(exc).__name__}
        yield key, result


if __name__ == "__main__":
    _, case, root, deps = sys.argv
    if case != "13406":
        raise ValueError("wrong issue")
    sys.path[:0] = [root, str(Path(root) / "tests"), deps]
    import django
    from django.conf import settings

    settings.configure(
        SECRET_KEY="test",
        INSTALLED_APPS=["queryset_pickle"],
        DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
        USE_TZ=False,
        USE_L10N=False,
    )
    django.setup()
    print(json.dumps(dict(cases()), sort_keys=True))
