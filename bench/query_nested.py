"""Django 14140 follow-up on child counts near the surviving deletion's length test."""

import copy
import itertools
import json
import sys


def cases():
    from django.db import connection, models
    from django.db.models import Q

    class Example(models.Model):
        id = models.AutoField(primary_key=True)

        class Meta:
            app_label = "fixture"

    with connection.schema_editor() as schema:
        schema.create_model(Example)
    for number in range(1, 7):
        Example.objects.create(id=number)

    def evaluate(condition):
        return list(Example.objects.filter(condition).order_by("pk").values_list("pk", flat=True))

    def rebuild(condition):
        _, args, kwargs = condition.deconstruct()
        return Q(*args, **kwargs)

    operations = {
        "roundtrip": rebuild,
        "and-left": lambda q: Q() & q,
        "or-right": lambda q: q | Q(),
        "copy": copy.copy,
        "deep-copy": copy.deepcopy,
    }
    for width, depth, connector, negated in itertools.product(
        range(1, 5), range(1, 4), ("AND", "OR"), (False, True)
    ):
        child = Q(*[("pk__gt", n) for n in range(1, width + 1)])
        q = child
        for _ in range(depth):
            q = Q(q, _connector=connector)
        q.negated = negated
        direct = evaluate(q)
        # Every leaf compares the primary key to one of 1..width. The leaves
        # are conjoined. Enclosing levels have exactly one child.
        expected = [n for n in range(1, 7) if (n > width) != negated]
        if direct != expected:
            raise ValueError("direct query disagrees with independent predicate")
        try:
            path, args, kwargs = q.deconstruct()
            canonical = (
                path == "django.db.models.Q"
                and args == tuple(q.children)
                and kwargs
                == {
                    **({"_connector": "OR"} if connector == "OR" else {}),
                    **({"_negated": True} if negated else {}),
                }
            )
        except (TypeError, AttributeError, KeyError, IndexError, ValueError):
            canonical = False
        observations = {}
        for name, operation in operations.items():
            try:
                observations[name] = evaluate(operation(q))
            except (TypeError, AttributeError, KeyError, IndexError, ValueError) as exc:
                observations[name] = {"exception": type(exc).__name__}
        yield (
            f"{width}/{depth}/{connector}/{int(negated)}",
            {"direct": direct, "canonical": canonical, "results": observations},
        )


if __name__ == "__main__":
    _, case, root, deps = sys.argv
    if case != "14140":
        raise ValueError("wrong issue")
    sys.path[:0] = [root, deps]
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
