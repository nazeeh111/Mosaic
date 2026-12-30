import unittest
from copy import deepcopy

from bench.verify_history import FILE, read_gz, verify


class HistoryStudy(unittest.TestCase):
    def test_import_and_resume(self):
        data = verify(read_gz(FILE))
        a = data["trials"]["long/live"]
        b = data["trials"]["resumed/sixteen"]
        self.assertEqual(a["trace"], b["trace"])
        self.assertEqual(a["patch"], b["patch"])

    def test_prior_miss_and_receipts_matter(self):
        data = read_gz(FILE)
        for change in ("omit", "patch", "cache", "order", "snapshot"):
            with self.subTest(change=change), self.assertRaises(ValueError):
                altered = deepcopy(data)
                trials = altered["trials"]
                final = trials["resumed/sixteen"]
                if change == "omit":
                    del trials["pause/sixteen"]
                elif change == "patch":
                    final["patch"] = "0" * 64
                elif change == "cache":
                    final["receipt"]["cost"]["cache_hits"] -= 1
                elif change == "order":
                    final["trace"][-3:-1] = reversed(final["trace"][-3:-1])
                else:
                    altered["imports"]["new"]["receipt"] = "0" * 64
                verify(altered)
