import contextlib
import copy
import gzip
import io
import json
import unittest

from bench.excerpt_screen import RESULTS, report
from bench.verify_excerpt import FILE, GRADE, check, read


class ExcerptRecords(unittest.TestCase):
    def test_screen_and_independent_checks(self):
        rows = json.loads(gzip.decompress(RESULTS.read_bytes()))
        with contextlib.redirect_stdout(io.StringIO()):
            report(rows)
            check(read(GRADE), read(FILE))
        extra = {
            (key, e["label"]) for key, row in rows.items() for e in row["events"] if e["additional"]
        }
        self.assertEqual(extra, {("sympy__sympy-19495", "lines-53")})

    def test_earlier_assertion_or_retrieval_cannot_be_relabelled(self):
        for mutate in (
            lambda d: d["previous"]["reference"]["checks"].update(test_subs_CondSet=True),
            lambda d: d["certification"]["data"].update(new_over_failed_pool=True),
            lambda d: d["certification"]["data"]["confirmations"].pop(),
            lambda d: d["certification"]["data"]["inputs"][0].update(passed=True),
        ):
            data = copy.deepcopy(read(GRADE))
            mutate(data)
            with self.assertRaises(ValueError), contextlib.redirect_stdout(io.StringIO()):
                check(data, read(FILE))
