"""Issue-only behaviors for the paired expansion study. Compatible with Python 3.9."""

import json
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser

NAMES = {
    "12262": ["override", "include", "duplicate", "default", "unknown", "required", "mixed"],
    "14534": ["format", "explicit", "prefix", "groups", "default", "ordinary"],
    "15103": ["function", "filter", "template", "named", "escaping", "unicode"],
    "16429": ["month", "year", "offset", "reverse", "days", "naive", "future"],
    "16667": ["year", "month", "day", "negative", "optional", "leap", "invalid", "blank"],
    "13091": ["reflected", "different", "protocol", "unknown", "symbol", "integer"],
    "15809": ["minimum", "maximum", "identity", "finite", "infinite", "symbol"],
    "20438": ["product", "reverse", "asymmetric", "superset", "disjoint", "interval"],
}


def tags():
    from django.template import Context, Engine, Library, TemplateSyntaxError

    library = Library()
    engine = Engine(loaders=[("django.template.loaders.locmem.Loader", {"tag": "{{ text }}"})])
    engine.template_builtins.append(library)

    @library.simple_tag
    def greet(*, word="hello"):
        return word

    @library.simple_tag
    def name(*, who):
        return who

    @library.simple_tag
    def pair(first, *, last, join=":"):
        return first + join + last

    @library.inclusion_tag("tag")
    def phrase(*, word="hi"):
        return {"text": word}

    def render(source):
        return engine.from_string("{% " + source + " %}").render(Context({}))

    def rejects(source, reason):
        try:
            render(source)
        except TemplateSyntaxError as error:
            return reason in str(error)
        return False

    return [
        lambda: render("greet word='hi'") == "hi",
        lambda: render("phrase word='hey'") == "hey",
        lambda: rejects("name who='A' who='B'", "multiple values for keyword argument 'who'"),
        lambda: render("greet") == "hello",
        lambda: rejects("greet where='here'", "unexpected keyword argument 'where'"),
        lambda: rejects("name", "did not receive") and render("name who='Amy'") == "Amy",
        lambda: render("pair 'a' join='+' last='b'") == "a+b",
    ]


def labels():
    from django import forms

    def ids(auto_id="id_%s", prefix=None, attrs=None, grouped=False):
        options = [("a", "A"), ("b", "B")]
        if grouped:
            options = [("G", options), ("c", "C")]

        class Order(forms.Form):
            items = forms.MultipleChoiceField(
                choices=options, widget=forms.CheckboxSelectMultiple(attrs=attrs)
            )

        widgets = list(Order(auto_id=auto_id, prefix=prefix)["items"])
        return [w.id_for_label for w in widgets]

    class Single(forms.Form):
        item = forms.CharField()

    return [
        lambda: ids("row-%s") == ["row-items_0", "row-items_1"],
        lambda: ids(attrs={"id": "product"}) == ["product_0", "product_1"],
        lambda: ids("k_%s", "a") == ["k_a-items_0", "k_a-items_1"],
        lambda: ids("x%s", grouped=True) == ["xitems_0_0", "xitems_0_1", "xitems_1"],
        lambda: ids() == ["id_items_0", "id_items_1"],
        lambda: Single(auto_id="k%s")["item"].id_for_label == "kitem",
    ]


def scripts():
    from django.template import Context, Engine
    from django.template.defaultfilters import json_script as filtered
    from django.utils.html import json_script

    class Reader(HTMLParser):
        def __init__(self):
            super().__init__()
            self.nodes = []
            self.text = ""

        def handle_starttag(self, tag, attrs):
            self.nodes.append((tag, dict(attrs)))

        def handle_data(self, data):
            self.text += data

    def check(raw, value, name=None):
        reader = Reader()
        reader.feed(str(raw))
        reader.close()
        attrs = {"type": "application/json"}
        if name is not None:
            attrs["id"] = name
        return reader.nodes == [("script", attrs)] and json.loads(reader.text) == value

    def rendered():
        template = Engine().from_string("{{ item|json_script }}")
        return check(template.render(Context({"item": [3]})), [3])

    def escaped():
        result = json_script("<>&", "a&b")
        return check(result, "<>&", "a&b") and "<>&" not in result

    return [
        lambda: check(json_script(3), 3),
        lambda: check(filtered({"item": 1}), {"item": 1}),
        rendered,
        lambda: check(filtered(None, "demo"), None, "demo"),
        escaped,
        lambda: check(json_script("雪"), "雪"),
    ]


def intervals():
    from django.utils.timesince import timesince, timeuntil

    def date(year=2020, month=1, day=10, tz=timezone.utc):  # noqa: UP017 - imports on Python 3.9
        return datetime(year, month, day, 13, 20, tzinfo=tz)

    offset = timezone(timedelta(hours=5, minutes=30))

    def matches(start, end, wanted, fn=timesince):
        return str(fn(start, end)).replace("\xa0", " ") == wanted

    return [
        lambda: matches(date(), date(month=2), "1 month"),
        lambda: matches(date(), date(2021, 3), "1 year, 2 months"),
        lambda: matches(date(tz=offset), date(month=5, tz=offset), "4 months"),
        lambda: matches(date(month=3), date(), "2 months", timeuntil),
        lambda: matches(date(), date(day=12), "2 days"),
        lambda: matches(date(tz=None), date(month=4, tz=None), "3 months"),
        lambda: matches(date(month=2), date(), "0 minutes"),
    ]


def dates():
    from django import forms

    def valid(y, m, d, required=True):
        class Booking(forms.Form):
            arrival = forms.DateField(required=required, widget=forms.SelectDateWidget())

        data = {f"arrival_{key}": str(val) for key, val in zip(("year", "month", "day"), (y, m, d))}
        return Booking(data).is_valid()

    large = 2**64
    return [
        lambda: not valid(large, 1, 1),
        lambda: not valid(2024, large, 1),
        lambda: not valid(2024, 1, large),
        lambda: not valid(-large, 1, 1),
        lambda: not valid(large, 1, 1, False),
        lambda: valid(2024, 2, 29),
        lambda: not valid(2023, 2, 29),
        lambda: valid("", "", "", False),
    ]


def comparison():
    from sympy import Basic, Integer, Symbol

    class External:
        def __eq__(self, rhs):
            return isinstance(rhs, Basic)

        def __ne__(self, rhs):
            return "different"

    item = Basic()
    return [
        lambda: (item == External()) is True,
        lambda: (item != External()) == "different",
        lambda: item.__eq__(object()) is NotImplemented,
        lambda: (item != object()) is True,
        lambda: Symbol("x") != Symbol("y") and Symbol("x") == Symbol("x"),
        lambda: Integer(1) == 1 and Integer(1) != 2,
    ]


def extrema():
    from sympy import Max, Min, Symbol, oo

    s = Symbol("s", real=True)
    return [
        lambda: Min() == oo,
        lambda: Max() == -oo,
        lambda: Min(Min(), 3) == 3 and Max(Max(), 3) == 3,
        lambda: Min(3, -2, 1) == -2 and Max(3, -2, 1) == 3,
        lambda: Max(oo, -1) == oo and Min(-oo, 1) == -oo,
        lambda: Min(s) == s and Max(s) == s,
    ]


def subsets():
    from sympy import FiniteSet, Interval, ProductSet

    a, b = FiniteSet(1, 2), FiniteSet(3)
    square = ProductSet(a, a)
    pairs = FiniteSet((1, 1), (1, 2), (2, 1), (2, 2))
    return [
        lambda: square.is_subset(pairs) is True,
        lambda: pairs.is_subset(square) is True,
        lambda: ProductSet(a, b).is_subset(FiniteSet((1, 3), (2, 3))) is True,
        lambda: pairs.is_superset(square) is True,
        lambda: (
            not ProductSet(a, b).is_subset(pairs) and ProductSet(a, b).is_subset(pairs) is not None
        ),
        lambda: Interval(1, 2).is_subset(Interval(0, 4)) is True,
    ]


FACTORIES = {
    "12262": tags,
    "14534": labels,
    "15103": scripts,
    "16429": intervals,
    "16667": dates,
    "13091": comparison,
    "15809": extrema,
    "20438": subsets,
}
