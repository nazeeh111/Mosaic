"""Check Django output without using its JSON or HTML encoder as the oracle."""

import datetime
import html
import json
import sys
import uuid
from decimal import Decimal
from pathlib import Path


def scenarios():
    from django.template import Context, Engine
    from django.template.defaultfilters import json_script as apply_filter
    from django.utils.html import json_script as emit

    def markup(value, label):
        payload = json.dumps(value, ensure_ascii=True)
        payload = payload.replace("&", r"\u0026").replace(">", r"\u003E").replace("<", r"\u003C")
        attribute = (
            ' id="' + html.escape(str(label[0]), quote=True) + '"' if label and label[0] else ""
        )
        return "<script" + attribute + ' type="application/json">' + payload + "</script>"

    values = [
        (datetime.date(2035, 3, 1), "2035-03-01"),
        (Decimal("-12.300"), "-12.300"),
        (uuid.UUID(int=72), "00000000-0000-0000-0000-000000000048"),
        ({"at": [datetime.date(1999, 12, 31), Decimal("0.25")]}, {"at": ["1999-12-31", "0.25"]}),
    ]
    for val in ["«\u2028a&b\u2029»", {"item": ["a>b", "µ<3", 1, False]}, ["\\", "\n", None]]:
        values.append((val, val))
    engine = Engine()
    ids = [
        (),
        (None,),
        ("",),
        (0,),
        (False,),
        ("0",),
        ("one-two",),
        ("a'b\"c",),
        ("α&β",),
        ("x<y>",),
    ]
    for data, expected in values:
        for args in ids:
            wanted = markup(expected, args)
            for fn in [emit, apply_filter]:
                try:
                    yield str(fn(data, *args)) == wanted
                except (ValueError, TypeError):
                    yield False
            for auto in (False, True):
                try:
                    template = engine.from_string(
                        "{{ entry|json_script:tag }}" if args else "{{ entry|json_script }}"
                    )
                    context = Context(
                        {"entry": data, "tag": args[0] if args else None}, autoescape=auto
                    )
                    yield template.render(context) == wanted
                except Exception:  # noqa: BLE001 - inability to render this template fails the case
                    yield False


if __name__ == "__main__":
    root, deps = sys.argv[1:]
    sys.path[:0] = [str(Path(root).resolve()), str(Path(deps).resolve())]
    import django
    from django.conf import settings

    settings.configure(SECRET_KEY="fixture", USE_TZ=False, USE_L10N=False, INSTALLED_APPS=[])
    django.setup()
    results = list(scenarios())
    if len(results) != 280:
        raise ValueError("missing comparison")
    print(json.dumps({"markup": all(results)}))
    print(sum(results), len(results), file=sys.stderr)
