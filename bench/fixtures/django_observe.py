"""Run via python3.11 -IB observe.py ISSUE /absolute/deps in a Django checkout."""

import datetime
import json
import os
import re
import sys
from unittest.mock import patch

issue, deps = sys.argv[1:]
if not os.path.isabs(deps):
    raise ValueError("Absolute dependency path required")
sys.path[:0] = [os.getcwd(), deps]
# Skip the alpha builds' optional git version lookup.
with patch.dict(os.environ, PATH=""):
    import django
from django.conf import settings

settings.configure(
    SECRET_KEY="local-observation",
    INSTALLED_APPS=[],
    LANGUAGE_CODE="en",
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
    DATE_FORMAT="j-m-Y",
    USE_I18N=True,
    USE_TZ=False,
)
django.setup()
from django import forms

results = {}


def observe(name, fn, *args, **kwargs):
    try:
        results[name] = {"value": fn(*args, **kwargs)}
    except Exception as exc:  # noqa: BLE001 - exception names are experimental outcomes
        results[name] = {
            "exception": type(exc).__name__,
            "message": re.sub(r"0x[0-9a-fA-F]+", "0x...", str(exc)),
        }


def formsets():
    from django.forms.utils import ErrorList

    class Traced(ErrorList):
        def __init__(self, initlist=None, error_class=None):
            self.tag = error_class
            super().__init__(initlist, error_class)

    class Row(forms.Form):
        units = forms.IntegerField(min_value=1)

        def clean(self):
            raise forms.ValidationError("Check row", code="row")

    class Batch(forms.BaseFormSet):
        def clean(self):
            raise forms.ValidationError(
                [
                    forms.ValidationError("A < B", code="order"),
                    forms.ValidationError("A & B", code="pair"),
                ]
            )

    def sample(errors):
        return [
            getattr(errors, "tag", None),
            errors.error_class,
            str(errors),
            [e.code for e in errors.as_data()],
        ]

    data = {"lot-TOTAL_FORMS": "1", "lot-INITIAL_FORMS": "0", "lot-0-units": "0"}

    def check(payload, base=forms.BaseFormSet, cls=Traced):
        group = forms.formset_factory(Row, formset=base)(payload, prefix="lot", error_class=cls)
        return [
            group.is_valid(),
            sample(group.non_form_errors()),
            [{key: sample(err) for key, err in row.items()} for row in group.errors],
        ]

    observe("unbound", check, None)
    observe("bad_management", check, {})
    observe("row_only", check, data)
    observe("batch_and_row", check, data, Batch)
    observe("default_list", check, data, Batch, ErrorList)


def formats():
    from django.template.defaultfilters import date
    from django.utils.formats import get_format, reset_format_cache
    from django.utils.translation import gettext_lazy

    for key, lang, localized in [
        ("DATE_FORMAT", "de", True),
        ("DATE_INPUT_FORMATS", "fr", True),
        ("FIRST_DAY_OF_WEEK", "de", True),
        ("DATE_FORMAT", None, False),
        ("d/m/Y", "fr", True),
    ]:
        for kind, arg in (("lazy", gettext_lazy(key)), ("plain", key)):
            reset_format_cache()
            observe(f"{key}-{lang}-{kind}", get_format, arg, lang, localized)
    for kind, arg in (("lazy", gettext_lazy("Y.m.d")), ("plain", "Y.m.d")):
        reset_format_cache()
        observe(f"filter-{kind}", date, datetime.date(2024, 2, 29), arg)


def callbacks():
    from django.db import models

    class Parcel(models.Model):
        zone = models.CharField(max_length=8, blank=True)
        note = models.CharField(max_length=32, blank=True)

        class Meta:
            app_label = "local"

    calls = []

    def mark(source):
        def callback(field, **kwargs):
            calls.append([source, field.name])
            result = field.formfield(**kwargs)
            result.required = field.name == source
            return result

        return callback

    def check(mode):
        calls.clear()

        class ParcelForm(forms.ModelForm):
            class Meta:
                model = Parcel
                fields = ["note", "zone"]  # noqa: RUF012 - intentional Django field metadata
                formfield_callback = mark("zone")

        factory = forms.modelform_factory
        form = ParcelForm
        if mode == "subset":
            form = factory(Parcel, form=form, fields=["zone"], labels={"zone": "Area"})
        if mode in ("override", "nested"):
            form = factory(Parcel, form=form, formfield_callback=mark("note"))
        if mode in ("inherited", "nested"):
            form = factory(Parcel, form=form)
        bound = form({})
        return [
            calls.copy(),
            [[name, f.label, f.required] for name, f in bound.fields.items()],
            bound.is_valid(),
            list(bound.errors),
        ]

    for mode in ("direct", "inherited", "subset", "override", "nested"):
        observe(mode, check, mode)


{"14608": formsets, "15741": formats, "15916": callbacks}[issue]()
print(json.dumps(results, sort_keys=True, default=str))
