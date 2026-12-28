"""From the checkout run python3.11 -IB creation.py 14725 /absolute/deps."""

import json
import os
import sys
from unittest.mock import patch

issue, deps = sys.argv[1:]
if issue != "14725" or not os.path.isabs(deps):
    raise ValueError("Expected 14725 and an absolute dependency directory")
sys.path[:0] = [os.getcwd(), deps]
with patch.dict(os.environ, PATH=""):  # Skip alpha release git version lookup.
    import django
from django.conf import settings

settings.configure(
    SECRET_KEY="local-observation",
    INSTALLED_APPS=[],
    USE_I18N=False,
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
)
django.setup()
from django import forms
from django.db import connection, models, transaction


class Shelf(models.Model):
    class Meta:
        app_label = "inventory"


class Item(models.Model):
    shelf = models.ForeignKey(Shelf, on_delete=models.CASCADE)
    label = models.CharField(max_length=12)
    count = models.IntegerField()

    class Meta:
        app_label = "inventory"


with connection.schema_editor() as schema:
    schema.create_model(Shelf)
    schema.create_model(Item)


def snapshot():
    return list(Item.objects.order_by("pk").values_list("pk", "shelf_id", "label", "count"))


def exercise(kind, flag, scenario, commit):
    options = dict(  # noqa: C408 - preserve the independently frozen syntax
        fields=["shelf", "label", "count"], can_delete=True, extra=2 if scenario == "new" else 0
    )
    if flag is not None:
        options["edit_only"] = flag
    shelf = Shelf.objects.create()
    if kind == "inline":
        cls = forms.inlineformset_factory(Shelf, Item, **options)
        scope = {"instance": shelf}
    else:
        cls = forms.modelformset_factory(Item, **options)
        scope = {"queryset": Item.objects.filter(shelf=shelf)}

    # A second shelf stays out of scope even when the first has no items.
    Item.objects.create(shelf=Shelf.objects.create(), label="outside", count=9)
    rows = []
    if scenario == "mixed":
        for label, count in [("revise", 7), ("steady", 1), ("remove", 1)]:
            obj = Item.objects.create(shelf=shelf, label=label, count=1)
            rows.append((obj.pk, label, count))
    initial = len(rows)
    rows += [("", "incoming", 3), ("", "another", 4)]
    data = {"bin-INITIAL_FORMS": str(initial), "bin-TOTAL_FORMS": str(len(rows))}
    for i, (pk, label, count) in enumerate(rows):
        row = {"id": pk, "shelf": shelf.pk, "label": label, "count": count}
        if label == "remove":
            row["DELETE"] = "on"
        data.update({f"bin-{i}-{key}": str(value) for key, value in row.items()})

    group = cls(data, prefix="bin", **scope)
    out = {"valid": group.is_valid(), "before": snapshot()}
    if not out["valid"]:
        return out
    pending = group.save(commit=commit)
    out["returned"] = [(o.pk, o.label, o.count) for o in pending]
    out["deleted"] = [o.label for o in group.deleted_objects]
    out["changed"] = [(o.label, fields) for o, fields in group.changed_objects]
    out["after_save"] = snapshot()
    if not commit:
        for o in group.deleted_objects:
            o.delete()
        for o in pending:
            o.save()
        group.save_m2m()
        out["after_caller"] = snapshot()
    return out


results = {}
for kind in ("model", "inline"):
    for mode, flag in (("only", True), ("default", None), ("off", False)):
        for scenario in ("mixed", "new"):
            for commit in (True, False):
                name = f"{kind}-{mode}-{scenario}-{'direct' if commit else 'deferred'}"
                try:
                    with transaction.atomic():
                        results[name] = exercise(kind, flag, scenario, commit)
                        transaction.set_rollback(True)
                except Exception as exc:  # noqa: BLE001 - record all observed exception classes
                    results[name] = {"exception": type(exc).__name__}
print(json.dumps(results, sort_keys=True))
