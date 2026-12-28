"""Two small regressions distilled from previously exposed Django failures."""

import functools
import os
import sys
from unittest.mock import patch


def endpoint(*args, **kwargs):
    return args, kwargs


def check(mode):
    from django.urls import ResolverMatch

    if mode == "bound":
        view = functools.partial(endpoint, "left", kind="red")
        wrapped = functools.update_wrapper(view, endpoint)
        found = ResolverMatch(wrapped, ("right",), {"page": 3})
        return repr(wrapped) in repr(found)
    if mode == "quotes":
        label = "cafe '2'"
        pattern = "^path/([0-9]+)/\\n$"
        text = repr(ResolverMatch(endpoint, (), {}, url_name=label, route=pattern))
        return f"url_name={label!r}" in text and f"route={pattern!r}" in text
    raise ValueError("unknown fixture")


def main(mode, deps):
    sys.path[:0] = [os.getcwd(), deps]
    with patch.dict(os.environ, PATH=""):
        import django
    from django.conf import settings

    settings.configure(SECRET_KEY="observation", INSTALLED_APPS=[], USE_I18N=False)
    django.setup()
    return int(not check(mode))


if __name__ == "__main__":
    try:
        status = main(*sys.argv[1:])
    except Exception:  # noqa: BLE001 - separate harness errors from assertion failures
        import traceback

        traceback.print_exc()
        status = 2
    raise SystemExit(status)
