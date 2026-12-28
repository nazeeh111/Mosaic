"""Run independently of Mosaic under the target project's interpreter."""

import contextlib
import json
import sys
from html.parser import HTMLParser
from pathlib import Path


def scripts():
    import django
    from django.conf import settings

    settings.configure(SECRET_KEY="test", USE_TZ=False, USE_L10N=False, INSTALLED_APPS=[])
    django.setup()
    from django.template import Context, Engine
    from django.template.defaultfilters import json_script as filtered
    from django.utils.html import json_script

    class Reader(HTMLParser):
        def __init__(self):
            super().__init__()
            self.nodes = []
            self.content = ""

        def handle_starttag(self, tag, attrs):
            self.nodes.append((tag, sorted(attrs)))

        def handle_endtag(self, tag):
            self.nodes.append(("/" + tag, []))

        def handle_data(self, text):
            self.content += text

    engine = Engine()

    explicit = engine.from_string("{{ data|json_script:key }}")

    def template(data, *labels):
        context = Context({"data": data, "key": labels[0] if labels else None})
        return (explicit if labels else engine.from_string("{{ data|json_script }}")).render(
            context
        )

    labels = [(), (None,), ("",), (False,), (0,), ("details",), ('a"&<b>',), ("سجل",), ("雪",)]
    values = [
        None,
        False,
        42,
        0,
        "",
        ["<", ">", "&"],
        {"msg": "</script><b>", "雪": 'x"y'},
        [{"items": [1, 2, None]}],
    ]
    for name, fn in (("function", json_script), ("filter", filtered), ("template", template)):
        for i, label in enumerate(labels):
            for j, value in enumerate(values):
                try:
                    source = str(fn(value, *label))
                    parser = Reader()
                    parser.feed(source)
                    parser.close()
                    (tag, attrs), end = parser.nodes
                    valid = (
                        tag == "script"
                        and end == ("/script", [])
                        and dict(attrs).get("type") == "application/json"
                        and len({k for k, v in attrs}) == len(attrs)
                        and not set(dict(attrs)) - {"id", "type"}
                        and json.dumps(json.loads(parser.content), sort_keys=True)
                        == json.dumps(value, sort_keys=True)
                        and not any(mark in parser.content for mark in "<>&")
                    )
                    yield [name, i, j, valid, attrs]
                except Exception as exc:  # noqa: BLE001 - retain all failed API observations
                    yield [name, i, j, False, type(exc).__name__]


def main():
    case, root, deps, mode, *_ = sys.argv[1:]
    sys.path[:0] = [
        str(Path(__file__).parent),
        str(Path(root).resolve()),
        str(Path(deps).resolve()),
    ]
    if mode == "empty":
        import django
        from django.conf import settings

        settings.configure(SECRET_KEY="test", USE_TZ=False, USE_L10N=False, INSTALLED_APPS=[])
        django.setup()
        from django.utils.html import json_script

        try:
            ok = " id=" not in str(json_script(1, ""))
        except (ValueError, TypeError):
            ok = False
        sys.exit(0 if ok else 1)
    if mode == "probe":
        from probes import NAMES, checks

        result = {}
        with contextlib.redirect_stdout(sys.stderr):
            try:
                tests = checks(case)
            except Exception:  # noqa: BLE001 - the original probe counts package import failure
                result = dict.fromkeys(NAMES[case], False)
            else:
                if len(tests) != len(NAMES[case]):
                    raise ValueError("public check count")
                for name, test in zip(NAMES[case], tests):
                    try:
                        result[name] = bool(test())
                    except Exception:  # noqa: BLE001 - each API has to work to pass
                        result[name] = False
        print(json.dumps(result))
        return
    if case == "15103":
        cases = list(scripts())
    elif case == "15809":
        from expanded_edges import extrema

        cases = list(extrema())
    else:
        raise ValueError("unknown case")
    if mode == "grid":
        print(json.dumps(cases, sort_keys=True))
    else:
        raise ValueError("unknown mode")


if __name__ == "__main__":
    main()
