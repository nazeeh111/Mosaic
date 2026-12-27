"""Three Django views. Only the first two are accessible during search."""

import contextlib
import importlib.abc
import importlib.util
import io
import json
import sys
import unittest
from datetime import datetime
from pathlib import Path


class Candidate(importlib.abc.MetaPathFinder):
    """Overlay only the editable modules on the pinned, unmodified checkout."""

    def find_spec(self, fullname, path, target=None):
        if fullname in {"django.forms.boundfield", "django.forms.forms", "django.forms.fields"}:
            source = Path.cwd().joinpath(*fullname.split(".")).with_suffix(".py")
            return importlib.util.spec_from_file_location(fullname, source)
        return None


def laws():
    from django import forms

    for kind, valid, invalid in (
        (forms.IntegerField, "107", "bad"),
        (forms.DecimalField, "7.1", "broken"),
        (forms.DateField, "2008-01-23", "not-a-date"),
    ):

        class Hidden(forms.Form):
            amount = kind(show_hidden_initial=True)

        for initial in (valid, invalid):
            form = Hidden({"amount": valid, "initial-amount": initial})
            yield form.is_valid() and form.has_changed() == (initial != valid)

    def check(second, micros):
        calls = []

        def initial():
            calls.append(1)
            return datetime(2019, 4, 30, 13, 21, second + len(calls), micros)  # noqa: DTZ001 - USE_TZ=False

        class Data(forms.Form):
            entry = forms.DateTimeField(disabled=True, initial=initial)

        form = Data({"entry": "ignore"})
        before = form["entry"].initial
        return (
            form.is_valid()
            and form.cleaned_data["entry"] == before
            and before.microsecond == 0
            and len(calls) == 1
            and not form.changed_data
        )

    for second in (1, 4, 29):
        for micros in (0, 2, 103917):
            yield check(second, micros)


def measure(mode):
    import probes

    if mode == "issue":
        names = probes.NAMES["14631"]
        try:
            examples = probes.checks("14631")
        except Exception:  # noqa: BLE001 - a candidate can fail to import
            return dict.fromkeys(names, False)
        outcomes = {}
        for name, query in zip(names, examples, strict=True):
            try:
                outcomes[name] = bool(query())
            except Exception:  # noqa: BLE001 - rejected API example
                outcomes[name] = False
        return outcomes

    try:
        probes.django_setup()
        if mode == "laws":
            facts = list(laws())
            return len(facts) == 15 and all(facts)
        if mode != "regression":
            raise RuntimeError(mode)
        from forms_tests.tests.test_forms import FormsTestCase

        case = FormsTestCase("test_changed_data")
        record = unittest.TestResult()
        case.run(record)
        return record.wasSuccessful() and record.testsRun == 1 and not record.skipped
    except (ImportError, SyntaxError, NameError, AttributeError, TypeError, ValueError):
        return False


if __name__ == "__main__":
    mode, root, deps = sys.argv[1:]
    sys.path[:0] = [str(Path(__file__).resolve().parent), root, str(Path(root) / "tests"), deps]
    sys.meta_path.insert(0, Candidate())
    with contextlib.redirect_stdout(io.StringIO()):
        value = measure(mode)
    if mode == "issue":
        print(json.dumps(value))
    else:
        raise SystemExit(0 if value else 1)
