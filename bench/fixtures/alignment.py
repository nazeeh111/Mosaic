"""Run one public Django regression scenario in the current source tree."""

# Preserve the independent driver's imports and explicit construction.
# Naive inputs are deliberate inputs to Django's make_aware.
# ruff: noqa: I001, DTZ001, C408, SIM117
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import Mock, patch


def dates():
    from datetime import datetime, timedelta
    from django.db import connections, models
    from django.db.backends.mysql.operations import DatabaseOperations as MySQL
    from django.utils import timezone

    # The Oracle SQL builder needs the driver constants, but no Oracle client.
    oracle_base = SimpleNamespace(Database=Mock())
    with patch.dict(sys.modules, {"django.db.backends.oracle.base": oracle_base}):
        from django.db.backends.oracle.operations import DatabaseOperations as Oracle

    class Event(models.Model):
        stamp = models.DateTimeField()

    paris = "Europe/Paris"
    late = timezone.make_aware(datetime(2017, 7, 6, 23, 40))
    early = timezone.make_aware(datetime(2017, 7, 6, 0, 30))
    if early.utcoffset() != timedelta(hours=2) or late.utcoffset() != timedelta(hours=2):
        raise RuntimeError("Invalid Paris summer time data")
    for alias in ("default", "legacy"):
        with connections[alias].schema_editor() as editor:
            editor.create_model(Event)
        for stamp in (late, early):
            Event.objects.using(alias).create(stamp=stamp)

    legacy = Event.objects.using("legacy")
    checks = {
        "sqlite_exact": legacy.filter(stamp=late).count() == 1,
        "sqlite_default_utc": Event.objects.filter(stamp__date=late.date()).count() == 2,
        "sqlite_same_zone_date": legacy.filter(stamp__date=late.date()).count() == 2,
    }
    with timezone.override("UTC"):
        checks["sqlite_other_zone_date"] = legacy.filter(
            stamp=early, stamp__date="2017-07-05"
        ).exists()
        checks["sqlite_other_zone_hour"] = legacy.filter(stamp=late, stamp__hour=21).exists()

    for name, backend, convert in (("mysql", MySQL, "CONVERT_TZ"), ("oracle", Oracle, "FROM_TZ")):
        ops = backend(connections["legacy"])
        local = ops.datetime_cast_date_sql("stamp", paris)
        checks[name + "_same_zone"] = "stamp" in local and convert not in local.upper()
        target = "America/New_York"
        remote = ops.datetime_cast_date_sql("stamp", target)
        checks[name + "_source_target"] = "stamp" in remote and 0 <= remote.find(
            paris
        ) < remote.find(target)
    return checks


def dbshell():
    from django.db.backends.postgresql.client import DatabaseClient

    options = dict(
        sslmode="verify-ca", sslrootcert="ca.crt", sslcert="client chain.crt", sslkey="client.key"
    )

    def run(**ssl):
        params = dict(database="demo", user="reader", host="example.invalid", port=5432, **ssl)
        conn = SimpleNamespace(get_connection_params=lambda: params)
        with patch.dict(os.environ, {"PGSSLMODE": "prefer", "PROBE": "keep"}, clear=True):
            with patch.object(subprocess, "run") as launch:
                DatabaseClient(conn).runshell()
                launch.assert_called_once()
                args, kwargs = launch.call_args
                return args[0], dict(kwargs["env"])

    argv, env = run(**options)
    checks = {key: env.get("PG" + key.upper()) == value for key, value in options.items()}
    _, plain = run()
    _, cert = run(sslcert="single.crt")
    checks.update(
        connection_args=argv
        == ["psql", "-U", "reader", "-h", "example.invalid", "-p", "5432", "demo"],
        unrelated_environment=env.get("PROBE") == "keep",
        no_ssl_options=plain == {"PGSSLMODE": "prefer", "PROBE": "keep"},
        cert_only=cert.get("PGSSLCERT") == "single.crt" and cert.get("PGSSLMODE") == "prefer",
    )
    return checks


def relations():
    from django.core.exceptions import FieldError
    from django.db import connection, models
    from django.db.models import FilteredRelation, Q

    class Author(models.Model):
        name = models.CharField(max_length=25)

    class Book(models.Model):
        author = models.ForeignKey(Author, on_delete=models.CASCADE)
        title = models.CharField(max_length=50)

    with connection.schema_editor() as editor:
        editor.create_model(Author)
        editor.create_model(Book)
    for name, titles in [
        ("Alice", ["Poem by Alice", "Notes"]),
        ("Bob", ["Letters"]),
        ("Clara", []),
    ]:
        author = Author.objects.create(name=name)
        for title in titles:
            Book.objects.create(author=author, title=title)

    def names(query):
        return sorted(query.values_list("name", flat=True))

    books = Author.objects.annotate(
        book_alice=FilteredRelation("book", condition=Q(book__title__iexact="poem by alice"))
    )
    letters = Author.objects.annotate(
        by_letter=FilteredRelation("book", condition=Q(book__title="Letters"))
    )
    checks = {
        "positive_filter": names(books.filter(book_alice__isnull=False)) == ["Alice"],
        "ordinary_exclude": names(Author.objects.exclude(book__title="Poem by Alice"))
        == ["Bob", "Clara"],
    }
    for name, query, expected in (
        (
            "exclude_matching",
            lambda: books.filter(name="Alice").exclude(book_alice__isnull=False),
            [],
        ),
        ("exclude_mixed", lambda: books.exclude(book_alice__isnull=False), ["Bob", "Clara"]),
        ("negated_q", lambda: books.filter(~Q(book_alice__isnull=False)), ["Bob", "Clara"]),
        ("other_alias", lambda: letters.exclude(by_letter__isnull=False), ["Alice", "Clara"]),
    ):
        try:
            checks[name] = names(query()) == expected
        except FieldError:
            checks[name] = False
    return checks


def commands():
    from django.core.management import call_command
    from django.core.management.base import BaseCommand

    events = []

    class Command(BaseCommand):
        def check(self, **kwargs):
            events.append("check")

        def handle(self, **options):
            events.append(options["verbosity"])

    def cli(*options, requires=True):
        events.clear()
        command = Command()
        command.requires_system_checks = requires
        with contextlib.redirect_stderr(io.StringIO()):
            try:
                command.run_from_argv(["manage.py", "probe", *options])
            except SystemExit as exc:
                if exc.code != 2 or "--skip-checks" not in options:
                    raise
                return None
        return events.copy()

    def api(**options):
        events.clear()
        call_command(Command(), **options)
        return events.copy()

    return {
        "listed_in_help": "--skip-checks"
        in Command().create_parser("manage.py", "probe").format_help(),
        "cli_default": cli() == ["check", 1],
        "cli_skip": cli("--skip-checks") == [1],
        "cli_with_verbosity": cli("-v", "3", "--skip-checks") == [3],
        "cli_no_checks_required": cli(requires=False) == [1],
        "api_default": api() == [1],
        "api_explicit_skip": api(skip_checks=True) == [1],
        "api_explicit_checks": api(skip_checks=False) == ["check", 1],
    }


def main(case, deps):
    root = Path.cwd()
    if not (root / "django" / "__init__.py").is_file() or not Path(deps).is_dir():
        raise FileNotFoundError("Expected Django source and dependency directories")
    sys.path[:0] = [str(root), deps]
    if case == "11138":
        os.environ["PYTZ_TZDATADIR"] = "/usr/share/zoneinfo"
    # Development releases try to invoke git for version metadata on import.
    with patch.object(subprocess, "Popen") as git:
        git.return_value.communicate.return_value = ("", "")
        import django
    from django.conf import settings

    sqlite = dict(ENGINE="django.db.backends.sqlite3", NAME=":memory:")
    settings.configure(
        SECRET_KEY="local-demo",
        INSTALLED_APPS=[__name__],
        USE_I18N=False,
        USE_TZ=True,
        TIME_ZONE="Europe/Paris",
        DATABASES={"default": sqlite, "legacy": dict(sqlite, TIME_ZONE="Europe/Paris")},
    )
    django.setup()
    check = {"11138": dates, "11239": dbshell, "11265": relations, "11292": commands}[case]
    print(json.dumps({"checks": check()}, sort_keys=True))


if __name__ == "__main__":
    main(*sys.argv[1:])
