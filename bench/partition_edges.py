"""Extra Django inputs, separate from the archived checks and all repair searches."""

import contextlib
import itertools
import json
import sys
from pathlib import Path


def forms():
    from django.forms.models import inlineformset_factory
    from model_formsets import models

    pairs = [
        ("uuid", models.UUIDPKParent, models.UUIDPKChild),
        ("alternate", models.ParentWithUUIDAlternateKey, models.ChildRelatedViaAK),
        ("auto-child", models.UUIDPKParent, models.AutoPKChildOfUUIDPKParent),
        ("auto-parent", models.AutoPKParent, models.UUIDPKChildOfAutoPKParent),
        ("editable", models.UUIDPKParent, models.ChildWithEditablePK),
    ]
    for (key, parent, child), state, fields, count, mode in itertools.product(
        pairs,
        ["implicit", "new", "saved"],
        ["__all__", ("name",)],
        (1, 2),
        ["unbound", "empty", "populated"],
    ):
        factory = inlineformset_factory(parent, child, fields=fields, extra=count)
        kwargs = {"prefix": "links"}
        if state != "implicit":
            instance = parent(name="Desk")
            if state == "saved":
                instance.save()
            kwargs["instance"] = instance
        if mode != "unbound":
            data = {"links-TOTAL_FORMS": str(count), "links-INITIAL_FORMS": "0"}
            for i in range(count):
                data[f"links-{i}-name"] = "alpha" if mode == "populated" and i == 0 else ""
            kwargs["data"] = data
        formset = factory(**kwargs)
        attr = formset.fk.remote_field.field_name
        original = getattr(formset.instance, attr)

        def observe(value, original=original):
            return "none" if value is None else "same" if value == original else "changed"

        group = f"{key}/{state}/{mode}"
        forms = list(formset.forms)
        valid = formset.is_valid() if mode != "unbound" else None
        yield [
            group,
            count,
            fields == "__all__",
            valid,
            observe(getattr(formset.instance, attr)),
            [
                [
                    observe(f.fields["parent"].initial),
                    observe(f.instance.parent_id),
                    sorted(f.errors.keys()),
                ]
                for f in forms
            ],
        ]


def constraints():
    from constraints.models import UniqueConstraintProduct as Item
    from django.core.exceptions import ValidationError
    from django.db.models import CheckConstraint, Q, UniqueConstraint
    from django.db.models.functions import Lower

    stored = Item.objects.create(name="Desk", color="red")
    probes = [
        Item(name="Desk", color="red"),
        Item(name="Desk", color="blue"),
        Item(name="desk", color="red"),
        Item(name="Lamp", color=None),
        stored,
    ]
    for variant, code, message in itertools.product(
        ["single", "compound", "expression", "conditional", "check"],
        [None, "custom", "unique", ""],
        [None, "Chosen message for %(name)s"],
    ):
        args = {"name": "local"}
        if code is not None:
            args["violation_error_code"] = code
        if message is not None:
            args["violation_error_message"] = message
        try:
            if variant == "check":
                rule = CheckConstraint(check=Q(color="blue"), **args)
            elif variant == "expression":
                rule = UniqueConstraint(Lower("name"), **args)
            else:
                names = ["name", "color"] if variant == "compound" else ["name"]
                cond = Q(color="red") if variant == "conditional" else None
                rule = UniqueConstraint(fields=names, condition=cond, **args)
        except TypeError:
            rule = None  # Older API without the optional code.
        for item, excluded in itertools.product(probes, [None, {"color"}, {"name"}]):
            if rule is None:
                yield [variant, "unsupported"]
                continue
            try:
                rule.validate(Item, item, exclude=excluded)
            except ValidationError as exc:
                yield [variant, "rejected", exc.code, exc.messages]
            else:
                yield [variant, "ok"]


def run(case):
    import django
    from django.conf import settings

    app = {"16950": "model_formsets", "16560": "constraints"}[case]
    settings.configure(
        SECRET_KEY="offline",
        DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
        INSTALLED_APPS=[app],
        DEFAULT_AUTO_FIELD="django.db.models.AutoField",
        USE_TZ=False,
        USE_L10N=False,
        LANGUAGE_CODE="en-us",
        TIME_ZONE="UTC",
        TEMPLATES=[
            {"BACKEND": "django.template.backends.django.DjangoTemplates", "APP_DIRS": True}
        ],
    )
    django.setup()
    from django.db import connection

    connection.creation.create_test_db(verbosity=0, autoclobber=True)
    return list(forms() if case == "16950" else constraints())


if __name__ == "__main__":
    case, project, deps = sys.argv[1:]
    root = Path(project).resolve()
    sys.path[:0] = [str(root), str(root / "tests"), str(Path(deps).resolve())]
    with contextlib.redirect_stdout(sys.stderr):
        rows = run(case)
    print(json.dumps(rows, sort_keys=True))
