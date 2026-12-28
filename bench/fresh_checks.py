"""Issue-derived public checks. This process never imports the reference implementation."""

from __future__ import annotations

import json
import os
import sys
from contextlib import redirect_stdout
from pathlib import Path


def view_match():
    from functools import partial

    from django.urls import ResolverMatch

    def endpoint(*args, **kwargs):
        return args, kwargs

    wrapped = partial(endpoint, "prebound", tone="indigo")
    match = ResolverMatch(wrapped, ("current",), {"page": 9})
    display = repr(match)
    direct = ResolverMatch(endpoint, (1,), {"id": 5}, "plain", namespaces=["wiki"])
    return {
        "underlying": "endpoint" in display,
        "bound": all(k in display for k in ("prebound", "tone", "indigo")),
        "incoming": all(k in display for k in ("current", "page", "9")),
        "dispatch": match.func(*match.args, **match.kwargs)
        == (("prebound", "current"), {"page": 9, "tone": "indigo"}),
        "wrapped": match[0] is wrapped and match[1:] == (("current",), {"page": 9}),
        "plain": direct.view_name == "wiki:plain" and "endpoint" in repr(direct),
    }


def formats():
    import datetime

    from django.template import Context, Template
    from django.utils.formats import get_format, reset_format_cache
    from django.utils.functional import lazy

    deferred = lazy(lambda s: s, str)

    def check(spec, lang=None):
        reset_format_cache()
        expected = get_format(spec, lang)
        reset_format_cache()
        actual = get_format(deferred(spec), lang)
        return expected == actual and isinstance(actual, str)

    def render():
        date = datetime.date(2018, 4, 13)
        ctx = Context({"when": date, "pattern": deferred("Y-m-d")})
        return Template("{{ when|date:pattern }}").render(ctx) == "2018-04-13"

    return {
        "custom": lambda: check("Y-m-d"),
        "setting": lambda: check("DATE_FORMAT"),
        "locale": lambda: check("DATE_FORMAT", "de"),
        "template": render,
        "literal": lambda: get_format("m/d/Y") == "m/d/Y",
    }


def form_errors():
    from django import forms
    from django.forms.utils import ErrorList

    class Item(forms.Form):
        title = forms.CharField()

    class Items(forms.BaseFormSet):
        def clean(self):
            raise forms.ValidationError("Group invalid")

    class Custom(ErrorList):
        pass

    factory = forms.formset_factory(Item, formset=Items, extra=0)
    payload = {"form-TOTAL_FORMS": 1, "form-INITIAL_FORMS": 0, "form-0-title": "valid"}

    def check(data, cls=ErrorList):
        errors = factory(data, error_class=cls).non_form_errors()
        return isinstance(errors, cls) and "nonform" in errors.error_class.split()

    def missing():
        errors = forms.formset_factory(Item)({}).non_form_errors()
        return bool(errors) and "nonform" in errors.error_class.split()

    def field():
        errors = Item({}).errors["title"]
        return "nonform" not in errors.error_class.split()

    return {
        "group": lambda: check(payload),
        "empty": lambda: check(None),
        "missing": missing,
        "custom": lambda: check(payload, Custom),
        "fields": field,
    }


def form_callback():
    from django import forms
    from django.db import models

    class Item(models.Model):
        title = models.CharField(max_length=20, blank=True)

        class Meta:
            app_label = "campaign"

    def observe(mode):
        calls = []

        def first(field, **kwargs):
            calls.append("first")
            return field.formfield(required=True, **kwargs)

        def second(field, **kwargs):
            calls.append("second")
            return field.formfield(required=False, **kwargs)

        class Custom(forms.ModelForm):
            class Meta:
                model = Item
                formfield_callback = first
                fields = ("title",)

        if mode == "direct":
            return Custom.base_fields["title"].required and calls == ["first"]
        calls.clear()
        if mode == "child":

            class Child(Custom):
                pass

            example = Child
        elif mode == "override":
            example = forms.modelform_factory(Item, form=Custom, formfield_callback=second)
            return not example.base_fields["title"].required and calls == ["second"]
        else:
            example = forms.modelform_factory(Item, form=Custom)
        return example.base_fields["title"].required and calls == ["first"]

    return {
        **{s: lambda mode=s: observe(mode) for s in ("direct", "factory", "child", "override")},
        "plain": lambda: (
            not forms.modelform_factory(Item, fields=["title"]).base_fields["title"].required
        ),
    }


def form_creation():
    from django.db import connection, models, transaction
    from django.forms import inlineformset_factory, modelformset_factory

    class Album(models.Model):
        class Meta:
            app_label = "campaign"

    class Song(models.Model):
        artist = models.CharField(max_length=40)
        album = models.ForeignKey(Album, on_delete=models.CASCADE, null=True)

        class Meta:
            app_label = "campaign"

    with connection.schema_editor() as editor:
        editor.create_model(Album)
        editor.create_model(Song)

    def check(inline=False, commit=True, option=True):
        with transaction.atomic():
            parent = Album.objects.create()
            song = Song.objects.create(artist="initial", album=parent)
            data = {
                "x-INITIAL_FORMS": "1",
                "x-TOTAL_FORMS": "2",
                "x-0-id": str(song.pk),
                "x-0-artist": "updated",
                "x-1-artist": "extra",
            }
            opts = {"fields": ["artist"], "extra": 0}
            if option is not None:
                opts["edit_only"] = option
            if inline:
                cls = inlineformset_factory(Album, Song, **opts)
                group = cls(data, prefix="x", instance=parent)
            else:
                cls = modelformset_factory(Song, **opts)
                group = cls(data, prefix="x", queryset=Song.objects.filter(album=parent))
            if not group.is_valid():
                transaction.set_rollback(True)
                return False
            edited = group.save(commit=commit)
            expected = ["updated"] if option else ["extra", "updated"]
            result = sorted(obj.artist for obj in edited) == expected
            if commit:
                result &= sorted(Song.objects.values_list("artist", flat=True)) == expected
            else:
                result &= list(Song.objects.values_list("artist", flat=True)) == ["initial"]
            transaction.set_rollback(True)
            return result

    return {
        "edit": check,
        "inline": lambda: check(inline=True),
        "pending": lambda: check(commit=False),
        "off": lambda: check(option=False),
        "ordinary": lambda: check(option=None),
    }


FACTORIES = {
    "14155": view_match,
    "14608": form_errors,
    "14725": form_creation,
    "15741": formats,
    "15916": form_callback,
}


def run(case, deps):
    sys.path[:0] = [str(Path.cwd()), str(deps)]
    os.environ["PYTZ_TZDATADIR"] = "/usr/share/zoneinfo"
    import django
    from django.conf import settings

    settings.configure(
        SECRET_KEY="local-django-check",
        INSTALLED_APPS=[],
        USE_I18N=True,
        LANGUAGE_CODE="en",
        USE_L10N=True,
        USE_TZ=False,
        DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
        TEMPLATES=[{"BACKEND": "django.template.backends.django.DjangoTemplates"}],
    )
    django.setup()
    outcomes = {}
    errors = {}
    for name, test in FACTORIES[case]().items():
        try:
            outcomes[name] = bool(test() if callable(test) else test)
        except Exception as e:  # noqa: BLE001 - measured public behavior, retain exception class
            errors[name] = type(e).__name__
            outcomes[name] = False
    return {"checks": outcomes, "exceptions": errors}


if __name__ == "__main__":
    with redirect_stdout(sys.stderr):
        reply = run(*sys.argv[1:])
    print(json.dumps(reply))
