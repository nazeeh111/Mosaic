"""An exhaustive negative result needs every distinct admissible program."""

import contextlib
import copy
import gzip
import io
import json
import unittest

from bench.reader_check import ARCHIVE
from bench.verify_reader import verify


class ReaderTrial(unittest.TestCase):
    def test_all_programs_and_tradeoff(self):
        data = json.loads(gzip.decompress(ARCHIVE.read_bytes()))
        with contextlib.redirect_stdout(io.StringIO()):
            counts = verify(data)
        self.assertEqual(sum(counts.values()), 3072)
        self.assertEqual(counts["price_stale"], 1260)
        self.assertEqual(counts["both_rebuild"], 120)
        self.assertEqual(data["pair"]["add"], [16])

    def test_missing_duplicate_or_flipped_trial(self):
        original = json.loads(gzip.decompress(ARCHIVE.read_bytes()))
        for change in (
            lambda t: t.pop(),
            lambda t: t[1].__setitem__(1, t[2][1]),
            lambda t: t[2].__setitem__(2, 3),
            lambda t: t[0].__setitem__(4, t[1][4]),
        ):
            data = copy.deepcopy(original)
            change(data["trials"])
            with self.assertRaises(ValueError):
                verify(data)
