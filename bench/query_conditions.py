"""Check that reconstructing a Django condition preserves its database result."""

import itertools
import json
import sys
from pathlib import Path


def cases():
    from django.db import connection, models
    from django.db.models import Exists, Q

    class Record(models.Model):
        id = models.AutoField(primary_key=True)
        amount = models.IntegerField()
        _negated = models.BooleanField()
        _connector = models.CharField(max_length=10)

        class Meta:
            app_label = "example"

    errors = [err.id for err in Record.check() if err.is_serious()]
    if errors:
        raise ValueError(errors)
    with connection.schema_editor() as schema:
        schema.create_model(Record)
    for n in range(4):
        Record.objects.create(amount=n, _negated=bool(n % 2), _connector="OR" if n == 1 else "AND")

    def evaluate(q):
        return list(Record.objects.filter(q).order_by("pk").values_list("pk", flat=True))

    constructors = {
        "empty": lambda: Q(),
        "keyword": lambda: Q(amount=2),
        "keywords": lambda: Q(amount=2, pk=3),
        "tuple": lambda: Q(("amount", 2)),
        "tuple-negated": lambda: Q(("_negated", True)),
        "tuple-connector": lambda: Q(("_connector", "OR")),
        "list": lambda: Q(["amount", 2]),
        "list-negated": lambda: Q(["_negated", True]),
        "list-connector": lambda: Q(["_connector", "OR"]),
        "list-in": lambda: Q(["amount__in", [1, 2]]),
        "nested": lambda: Q(Q(amount=2)),
        "boolean": lambda: Q(Exists(Record.objects.filter(amount=2))),
    }

    def rebuild(q):
        _, args, kwargs = q.deconstruct()
        return Q(*args, **kwargs)

    operations = {
        "roundtrip": rebuild,
        "and-left": lambda q: Q() & q,
        "and-right": lambda q: q & Q(),
        "or-left": lambda q: Q() | q,
        "or-right": lambda q: q | Q(),
    }
    for name, connector, negated in itertools.product(constructors, ["AND", "OR"], [False, True]):

        def make_query(factory=constructors[name], join=connector, negative=negated):
            q = factory()
            q.connector = join
            q.negated = negative
            return q

        q = make_query()
        # An unusable direct filter invalidates the fixture.
        baseline = evaluate(q)
        expected = {}
        if negated:
            expected["_negated"] = True
        if connector != "AND":
            expected["_connector"] = connector
        try:
            path, args, kwargs = q.deconstruct()
            canonical = (
                path == "django.db.models.Q" and args == tuple(q.children) and kwargs == expected
            )
        except (TypeError, AttributeError, IndexError, KeyError, ValueError):
            canonical = False
        results = {}
        for operation, fn in operations.items():
            try:
                results[operation] = evaluate(fn(make_query()))
            except (TypeError, AttributeError, IndexError, KeyError, ValueError) as exc:
                results[operation] = {"exception": type(exc).__name__}
        yield (
            f"{name}/{connector}/{int(negated)}",
            {"direct": baseline, "canonical": canonical, "results": results},
        )


if __name__ == "__main__":
    _, case, repo, dependencies = sys.argv
    if case != "14140":
        raise ValueError("wrong case")
    sys.path[:0] = [str(Path(repo)), dependencies]
    import django
    from django.conf import settings

    settings.configure(
        SECRET_KEY="test",
        INSTALLED_APPS=[],
        DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
        USE_TZ=False,
    )
    django.setup()
    print(json.dumps(dict(cases()), sort_keys=True))
