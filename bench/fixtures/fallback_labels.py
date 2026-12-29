"""Check an upstream Django tree in a fresh interpreter. No Mosaic imports."""

import json
import sys
from html.parser import HTMLParser
from itertools import product
from pathlib import Path


class Inputs(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []

    def handle_starttag(self, tag, attrs):
        if tag == "input":
            self.ids.append(dict(attrs).get("id"))


def field(widget, auto, prefix, attrs, group):
    raw = [("a", "One"), ("b", "Two")]
    options = [("G", raw), ("c", "Three")] if group else raw

    class Item(forms.Form):
        choice = forms.ChoiceField(choices=options, widget=widget(attrs=attrs))

    return Item(auto_id=auto, prefix=prefix)["choice"]


def disabled():
    return [w.id_for_label for w in field(forms.RadioSelect, False, "order", {}, False)] == [
        None,
        None,
    ]


def public(earlier):
    names = ("format", "explicit", "prefix", "groups", "default", "ordinary", "disabled")
    out = {}
    errors = []
    for name, check in zip(names, [*earlier, disabled], strict=True):
        try:
            out[name] = bool(check())
        except (KeyError, AttributeError, ValueError, IndexError, TypeError) as exc:
            errors.append([name, type(exc).__name__])
            out[name] = False
    return {"checks": out, "errors": errors}


def html():
    count = bad = errors = 0
    for args in product(
        [forms.CheckboxSelectMultiple, forms.RadioSelect],
        [False, True, "item-%s", "id_%s"],
        [None, "cart", "g-δ"],
        [None, {"id": "blue-rack"}, {"id": "a&b"}],
        [False, True],
    ):
        options = list(field(*args))
        if len(options) != 2 + int(args[-1]):
            raise ValueError("unexpected choice count")
        for item in options:
            count += 1
            parser = Inputs()
            parser.feed(item.tag())
            parser.close()
            (expected,) = parser.ids
            try:
                actual = item.id_for_label
            except (KeyError, ValueError, IndexError, AttributeError, TypeError):
                errors += 1
            else:
                bad += actual != expected
    return {"comparisons": count, "bad": bad, "errors": errors}


if __name__ == "__main__":
    root, deps, mode = sys.argv[1:]
    sys.path[:0] = [root, deps, str(Path(__file__).resolve().parents[1])]
    from probes import checks

    earlier = checks("14534")
    from django import forms
    from django.forms import boundfield, widgets

    for module in (boundfield, widgets):
        if not Path(module.__file__).samefile(
            Path(root) / "django/forms" / (module.__name__.split(".")[-1] + ".py")
        ):
            raise ValueError("wrong Django checkout")
    if mode == "public":
        answer = public(earlier)
    elif mode == "html":
        answer = html()
    elif mode == "mosaic":
        answer = public(earlier)["checks"]
    elif mode == "disabled":
        answer = [
            {k: w.data[k] for k in ("name", "index", "attrs")}
            for w in field(forms.RadioSelect, False, "order", {}, False)
        ]
    else:
        raise ValueError("unknown check")
    print(json.dumps(answer))
