"""Django 14534. Run with python -I -B runner.py ROOT DEPS."""
import json
import sys
from html.parser import HTMLParser
from pathlib import Path


class Markup(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.inputs, self.targets = [], []
        self.feed(str(html))
        self.close()

    def handle_starttag(self, tag, attrs):
        if tag in ('input', 'label'):
            attributes = dict(attrs)
            if len(attrs) != len(attributes):
                raise ValueError('duplicate attribute')
            if tag == 'input':
                self.inputs.append(attributes)
            else:
                self.targets.append(attributes.get('for'))


def check(condition):
    if not condition:
        raise AssertionError


def run(root, deps):
    if not (root / 'django/__init__.py').is_file() or not deps.is_dir():
        raise ValueError('paths')
    sys.path[:0] = [str(root), str(deps)]
    import django
    from django.conf import settings

    check(Path(django.__file__).resolve() == root / 'django/__init__.py')
    settings.configure(SECRET_KEY='local-check', USE_I18N=False, INSTALLED_APPS=[])
    django.setup()
    from django import forms
    from django.template import Context, Engine

    manual = Engine().from_string(
        '{% for item in field %}<label{% if item.id_for_label %} for="{{ item.id_for_label }}"{% endif %}>'
        '{{ item.choice_label }} {{ item.tag }}</label>{% endfor %}'
    )

    class Catalog(forms.CheckboxSelectMultiple):
        def create_option(self, *args, **kwargs):
            option = super().create_option(*args, **kwargs)
            option['attrs']['id'] = 'sku-' + option['value']
            return option

    options = [('ink', 'Ink'), ('paper', 'Paper'), ('foil', 'Foil')]
    grouped = [options[0], ('Stock', options[1:])]
    boxes, radio = forms.CheckboxSelectMultiple, forms.RadioSelect
    cases = [
        (boxes(), {}, options, 'id_material_0 id_material_1 id_material_2'),
        (boxes(), {'auto_id': 'edit-%s-control'}, options,
         'edit-material-control_0 edit-material-control_1 edit-material-control_2'),
        (boxes(), {'auto_id': 'pick:%s', 'prefix': 'lines-2'}, grouped,
         'pick:lines-2-material_0 pick:lines-2-material_1_0 pick:lines-2-material_1_1'),
        (radio(), {'auto_id': '%s-choice', 'prefix': 'job'}, grouped,
         'job-material-choice_0 job-material-choice_1_0 job-material-choice_1_1'),
        (radio(), {'auto_id': True}, options, 'material_0 material_1 material_2'),
        (boxes({'id': 'override'}), {'auto_id': 'row-%s'}, options,
         'override_0 override_1 override_2'),
        (radio({'id': 'x&y'}), {'auto_id': False}, options, 'x&y_0 x&y_1 x&y_2'),
        (boxes(), {'auto_id': False}, options, None),
        (Catalog(), {'auto_id': 'card-%s'}, grouped, 'sku-ink sku-paper sku-foil'),
    ]

    def exercise(widget, kwargs, choices, ids):
        multiple = 'prefix' in kwargs and widget.input_type == 'checkbox'
        kind = forms.MultipleChoiceField if multiple else forms.ChoiceField

        class Order(forms.Form):
            material = kind(choices=choices, widget=widget)

        name = kwargs.get('prefix', '') + ('-' if 'prefix' in kwargs else '') + 'material'
        data = {name: ['paper', 'foil']} if multiple else None
        field = Order(data=data, **kwargs)['material']
        expected = ids.split() if ids else [None] * len(options)
        check(field.id_for_label == '')
        check(len(field) == len(expected) == len(options))
        for item, target, (_, label) in zip(field, expected, options):
            value = item.id_for_label
            check(value == target or (target is None and value == ''))
            check(item.choice_label == label)
        for html in (manual.render(Context({'field': field})), str(field)):
            page = Markup(html)
            check(page.targets == expected)
            check([x.get('id') for x in page.inputs] == expected)
            check([x.get('value') for x in page.inputs] == [v for v, _ in options])
            check(all(x.get('name') == name and x.get('type') == widget.input_type
                      for x in page.inputs))
            if multiple:
                check(['checked' in x for x in page.inputs] == [False, True, True])

    failed = []
    for i, case in enumerate(cases, 1):
        try:
            exercise(*case)
        except Exception as error:
            failed.append([i, type(error).__name__])
    return dict(ok=not failed, total=len(cases), passed=len(cases)-len(failed), failed=failed)


if __name__ == '__main__':
    try:
        result = run(*(Path(arg).resolve() for arg in sys.argv[1:]))
    except Exception as error:
        result = dict(ok=False, error=type(error).__name__)
    print(json.dumps(result, separators=(',', ':')))
    sys.exit(0 if result['ok'] else 1)
