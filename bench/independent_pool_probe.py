"""Public observations from two historical pytest versions, run under Python 3.9 -bb."""

import io
import json
import logging
import sys
from pathlib import Path
from types import SimpleNamespace


def parameters(initial):
    from _pytest.setuponly import _show_fixture_action

    def render(value, phase):
        stream = io.StringIO()
        writer = SimpleNamespace(
            line=lambda: stream.write("\n"), write=stream.write, flush=stream.flush
        )
        config = SimpleNamespace(
            pluginmanager=SimpleNamespace(getplugin=lambda _: None),
            get_terminal_writer=lambda: writer,
        )
        fixture = SimpleNamespace(
            _fixturemanager=SimpleNamespace(config=config),
            scopenum=1,
            scope="function",
            argname="entry",
            argnames=["request", "source"],
        )
        if value is not ...:
            fixture.cached_param = value
        _show_fixture_action(fixture, phase)
        tail = " (fixtures used: source)" if phase == "SETUP" else ""
        if value is not ...:
            expected = str(value) if initial and isinstance(value, str) else repr(value)
            tail += "[" + expected + "]"
        return stream.getvalue() == "\n  " + phase.ljust(8) + " F entry" + tail

    for name, value, phase in (
        ("binary", b"sea", "SETUP"),
        ("binary_end", b"\x00\xff\n", "TEARDOWN"),
        ("text", "sea", "SETUP"),
        ("empty_text", "", "TEARDOWN"),
        ("integer", 21, "SETUP"),
        ("sequence", ("a", 3), "SETUP"),
        ("missing", ..., "SETUP"),
    ):
        yield name, type(value).__name__, lambda v=value, p=phase: render(v, p)


def levels():
    from _pytest.logging import LogCaptureFixture, LogCaptureHandler, caplog_handler_key

    def trial(initial, operations, temporary):
        handler = LogCaptureHandler()
        handler.setLevel(initial)
        fixture = LogCaptureFixture(SimpleNamespace(_store={caplog_handler_key: handler}))
        saved = {name: logging.getLogger(name).level for name in (None, "a", "b")}
        expected = initial
        try:
            for name, level in operations:
                fixture.set_level(level, name)
                if handler.level != level or logging.getLogger(name).level != level:
                    return False
                expected = level
            if temporary:
                with fixture.at_level(logging.ERROR, "b"):
                    if handler.level != logging.ERROR:
                        return False
                if handler.level != expected:
                    return False
            fixture._finalize()
            return handler.level == initial and all(
                logging.getLogger(name).level == level for name, level in saved.items()
            )
        finally:
            for name, level in saved.items():
                logging.getLogger(name).setLevel(level)
            handler.close()

    for name, initial, operations, temporary in (
        ("untouched", 11, [], False),
        ("scope", 12, [], True),
        ("root", 0, [(None, 20)], False),
        ("named", 11, [("a", 30)], False),
        ("change_twice", 9, [("a", 10), ("a", 20)], True),
        ("several", 23, [(None, 40), ("a", 20), ("b", 10)], False),
    ):
        yield name, None, lambda a=initial, b=operations, c=temporary: trial(a, b, c)


def main():
    task, source, deps, *options = sys.argv[1:]
    root = Path(source).resolve()
    sys.path[:0] = [str(root), str(Path(deps).resolve())]
    module = root / "_pytest" / ("logging.py" if task == "7571" else "setuponly.py")
    errors = {}
    try:
        compile(module.read_bytes(), str(module), "exec")
        import pytest

        examples = list(levels() if task == "7571" else parameters("initial" in options))
        if Path(pytest.__file__).resolve() != root / "pytest/__init__.py":
            raise ValueError("incorrect checkout")
    except (NameError, TypeError, ImportError, AttributeError, SyntaxError) as exc:
        tb = exc.__traceback__
        while tb is not None and Path(tb.tb_frame.f_code.co_filename).resolve() != module:
            tb = tb.tb_next
        if tb is None and not isinstance(exc, SyntaxError):
            raise
        print(json.dumps({"load": type(exc).__name__}))
        return
    checks, types = {}, {}
    for key, kind, example in examples:
        try:
            checks[key] = example()
        except (
            NameError,
            TypeError,
            ImportError,
            AttributeError,
            KeyError,
            ValueError,
            BytesWarning,
        ) as exc:
            checks[key] = False
            errors[key] = type(exc).__name__
        types[key] = kind
    print(json.dumps({"checks": checks, "types": types, "errors": errors}))


if __name__ == "__main__":
    main()
