"""The archived experiment's billing must survive a successful proposal."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from bench import cross_language as replay
from bench.php_runtime import CARBON
from mosaic.workspace import digest


class ReplayTests(unittest.TestCase):
    def test_proposal_confirmation_does_not_replace_the_reference_charge(self):
        base = {"file.php": "v0\n"}
        submitted = {"file.php": "v1\n"}
        ref = {"file.php": "v2\n"}
        key = digest(submitted)
        episode = {"terminal": key, "calls": 3, "reported_usd": 1.2, "observed_span_s": 4.0}

        def observe(case, data, mode, runtime):
            positive = data != b"v0\n"
            values = [positive] * (5 if mode.endswith("probe") else 60)
            return {"status": "ok", "wall": 10 if data == b"v2\n" else 1, "values": values}

        with (
            tempfile.TemporaryDirectory() as folder,
            mock.patch.object(replay, "load", return_value=(base, {key: submitted}, ref, episode)),
            mock.patch.object(replay, "trial", side_effect=observe),
        ):
            result = replay.run(CARBON, Path(folder), ([Path(__file__)],), 0)
            decisions = json.loads((Path(folder) / "sealed.json").read_bytes())
        self.assertEqual(result["status"], "scored")
        self.assertEqual(result["reference_cost"]["wall_s"], 30)
        self.assertEqual(result["reference_cost"]["queries"], 3)
        self.assertIn("evolve", decisions)
        self.assertEqual(result["total_gate"]["queries"], 2)
        for name, record in result["methods"].items():
            self.assertEqual(decisions[name]["answer"], key)
            self.assertEqual(record["kind"], "terminal")
            self.assertEqual(record["confirmation_s"], 1)
