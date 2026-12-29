"""Public behaviors for the two receiver experiments. Compatible with Python 3.9."""

import json
import sys
from html.parser import HTMLParser
from pathlib import Path


def permutations():
    from sympy.combinatorics.permutations import Cycle, Permutation, _af_new

    class Child(Permutation):
        pass

    class Grandchild(Child):
        pass

    def rotation(cls):
        return cls([1, 2, 0])

    def preserved(make, cls=Child):
        wanted = make(Permutation)
        answer = make(cls)
        return (
            type(wanted) is Permutation
            and type(answer) is cls
            and answer.array_form == wanted.array_form
            and answer.size == wanted.size
        )

    for name, make in {
        "identity": lambda c: c(size=4),
        "arity": lambda c: c(3),
        "cycle-args": lambda c: c(1, 3),
        "cycle-object": lambda c: c(Cycle(0, 2)),
        "nested": lambda c: c([[0, 2], [1, 3]]),
        "array": rotation,
        "copy-base": lambda c: c(rotation(Permutation)),
        "resize": lambda c: c(rotation(c), size=5),
        "array-factory": lambda c: c._af_new([1, 0]),
        "from-sequence": lambda c: c.from_sequence("cab"),
        "from-inversions": lambda c: c.from_inversion_vector([1, 0]),
        "unrank-lex": lambda c: c.unrank_lex(4, 8),
        "unrank-nonlex": lambda c: c.unrank_nonlex(4, 6),
        "unrank-tj": lambda c: c.unrank_trotterjohnson(4, 7),
        "josephus": lambda c: c.josephus(2, 4),
        "next-lex": lambda c: c([0, 1, 2]).next_lex(),
        "next-tj": lambda c: c([0, 1, 2]).next_trotterjohnson(),
        "next-nonlex": lambda c: c.unrank_nonlex(3, 1).next_nonlex(),
        "conjugate": lambda c: rotation(c) ^ c([1, 0, 2]),
        "shift": lambda c: rotation(c) + 1,
        "inverse": lambda c: ~rotation(c),
        "product": lambda c: rotation(c) * rotation(c),
        "power": lambda c: rotation(c) ** 2,
        "commutator": lambda c: rotation(c).commutator(c([1, 0, 2])),
        "multiply-inverse": lambda c: rotation(c).mul_inv(c([1, 0, 2])),
        "fast-product": lambda c: c.rmul_with_af(rotation(c), rotation(c)),
    }.items():
        yield name, lambda make=make: preserved(make)
    yield "two-level", lambda: preserved(lambda c: c(2), Grandchild)
    yield "module-factory", lambda: type(_af_new([1, 0])) is Permutation
    yield "ordinary-power", lambda: (rotation(Permutation) ** 3).array_form == [0, 1, 2]
    yield "ordinary-index", lambda: rotation(Permutation)(1) == 2
    yield "ordinary-length", lambda: (~rotation(Permutation)).size == 3


class Inputs(HTMLParser):
    def __init__(self):
        super().__init__()
        self.required = []

    def handle_starttag(self, tag, attrs):
        if tag == "input":
            self.required.append("required" in dict(attrs))


def widgets():
    import django
    from django import forms
    from django.conf import settings
    from django.core.exceptions import ValidationError

    settings.configure(SECRET_KEY="fixture", USE_TZ=False, USE_I18N=False, INSTALLED_APPS=[])
    django.setup()

    class Pair(forms.MultiWidget):
        def decompress(self, value):
            return [None] * len(self.widgets)

    class Composite(forms.MultiValueField):
        def compress(self, data_list):
            return tuple(data_list)

    def make(flags, *, all_fields=False, parent=True, enabled=True, hidden=False):
        children = [forms.CharField(required=flag) for flag in flags]
        widgets = [forms.TextInput() for _ in flags]
        if hidden:
            widgets[-1] = forms.HiddenInput()
        field = Composite(
            children, widget=Pair(widgets), required=parent, require_all_fields=all_fields
        )

        class Sample(forms.Form):
            values = field

        return Sample(use_required_attribute=enabled)

    def attributes(form):
        parser = Inputs()
        parser.feed(str(form["values"]))
        return parser.required

    for flags in ((False, True), (True, False), (True, True), (False, False), (False, True, False)):
        yield (
            "parts-" + "".join(str(int(x)) for x in flags),
            lambda flags=flags: attributes(make(flags)) == list(flags),
        )
    mixed = (False, True)
    yield "optional-parent", lambda: attributes(make(mixed, parent=False)) == [False, False]
    yield "all-required", lambda: attributes(make(mixed, all_fields=True)) == [True, True]
    yield "opt-out", lambda: attributes(make(mixed, enabled=False)) == [False, False]
    yield "hidden", lambda: attributes(make((True, True), hidden=True)) == [True, False]

    class Plain(forms.Form):
        values = forms.CharField()

    yield "plain", lambda: attributes(Plain()) == [True]
    yield "plain-opt-out", lambda: attributes(Plain(use_required_attribute=False)) == [False]

    def valid(values, required=True):
        field = make(mixed, parent=required).fields["values"]
        try:
            field.clean(values)
            return True
        except ValidationError:
            return False

    yield "empty-required", lambda: not valid(["", ""])
    yield "empty-optional", lambda: valid(["", ""], False)
    yield "missing-child", lambda: not valid(["yes", ""])
    yield "complete", lambda: valid(["", "yes"])


def main():
    case, deps = sys.argv[1:]
    sys.path[:0] = [str(Path.cwd()), deps]
    checks, errors = {}, {}
    try:
        for name, fn in {"14034": widgets, "12489": permutations}[case]():
            try:
                checks[name] = bool(fn())
            except Exception as exc:  # noqa: BLE001 - the experiment records exceptions separately
                checks[name] = False
                errors[name] = type(exc).__name__
    except Exception as exc:  # noqa: BLE001 - the experiment records exceptions separately
        print(json.dumps({"error": "load", "exception": type(exc).__name__}))
        return
    print(json.dumps({"checks": checks, "errors": errors}, sort_keys=True))


if __name__ == "__main__":
    main()
