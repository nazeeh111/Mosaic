"""Run from the checkout with python3.11 -IB resolver.py 14155 /absolute/deps."""

import functools
import json
import os
import sys
from unittest.mock import patch

issue, deps = sys.argv[1:]
if issue != "14155" or not os.path.isabs(deps):
    raise ValueError("Expected 14155 and an absolute dependency directory")
sys.path[:0] = [os.getcwd(), deps]
with patch.dict(os.environ, PATH=""):  # Skip Django's optional git lookup.
    import django
from django.conf import settings

settings.configure(
    SECRET_KEY="local-observation",
    INSTALLED_APPS=[],
    USE_I18N=False,
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
)
django.setup()
from django.urls.resolvers import RegexPattern, URLPattern, URLResolver

calls = []


def dispatch_crate(*args, **kwargs):
    calls.append(1)
    return args, kwargs


class ParcelDesk:
    __call__ = staticmethod(dispatch_crate)


def build_view():
    def scan_bin(*args, **kwargs):
        return dispatch_crate(*args, **kwargs)

    return scan_bin


def visible(value, text):
    # Accept literal text, Python string escaping, or JSON string escaping.
    forms = (
        value,
        repr(value)[1:-1],
        json.dumps(value)[1:-1],
        json.dumps(value, ensure_ascii=False)[1:-1],
    )
    return any(token in text for token in forms)


def observe(callback, target, bindings, named):
    route = r"^rack/(?P<lane>\d+)/$" if named else r"^rack/(\d+)/$"
    name = "dock" if named else None
    leaf = URLPattern(RegexPattern(route, name=name), callback)
    root = URLResolver(RegexPattern("^hub/"), [leaf], app_name="stock", namespace="west")
    match = root.resolve("hub/rack/42/")
    calls.clear()
    text = repr(match)
    out = {
        "target": target in text,
        "partial": "partial" in text.lower(),
        "bindings": [visible(item, text) for item in bindings],
        "context": [token in text for token in ("42", "stock", "west", "rack/")],
        "same_callback": match.func is callback and match[0] is callback,
        "same_args": match[1] is match.args and match[2] is match.kwargs,
        "metadata": [
            match.args,
            match.kwargs,
            match.url_name,
            match.route,
            match.app_names,
            match.app_name,
            match.namespaces,
            match.namespace,
            match.view_name,
        ],
        "tried": match.tried == [[leaf]],
        "calls_during_repr": len(calls),
    }
    out["invocation"] = match.func(*match.args, **match.kwargs)
    return out


partial = functools.partial
batch = "lot%{8},'\"\\λ\nend"
mark = "ink<&>/Ω"
wrapped = functools.update_wrapper(partial(dispatch_crate, batch, dye=mark), dispatch_crate)
scanner = build_view()
inner = functools.update_wrapper(partial(scanner, "first_box", aisle="yellow"), scanner)
cases = {
    "function": (dispatch_crate, "__main__.dispatch_crate", [], False),
    "callable": (ParcelDesk(), "__main__.ParcelDesk", [], True),
    "empty": (partial(dispatch_crate), "dispatch_crate", [], False),
    "simple": (
        partial(dispatch_crate, "cobalt", weight=761),
        "dispatch_crate",
        ["cobalt", "weight", "761"],
        False,
    ),
    "special": (
        partial(dispatch_crate, batch, dye=mark),
        "dispatch_crate",
        [batch, "dye", mark],
        True,
    ),
    "wrapped": (wrapped, "dispatch_crate", [batch, "dye", mark], False),
    "nested": (
        partial(inner, "second_box", seal="green"),
        "scan_bin",
        ["first_box", "aisle", "yellow", "second_box", "seal", "green"],
        True,
    ),
}
results = {}
for key, args in cases.items():
    try:
        results[key] = observe(*args)
    except Exception as exc:  # noqa: BLE001 - record each failing case separately
        results[key] = {"exception": type(exc).__name__}
print(json.dumps(results, sort_keys=True))
