import tempfile
import unittest
from pathlib import Path

from bench.verify_recovery import (
    HERE,
    apply,
    export,
    files,
    put,
    read,
    reconstruct,
    records,
)


class RecoveryRecipes(unittest.TestCase):
    def test_public_references_and_failed_pools(self):
        for case, recipe in read(HERE / "recipes.json").items():
            row, expected, failed = records(case)
            originals = {e["tree"] for e in row["pool"].values() if "tree" in e}
            if "first" in expected:
                originals.add(expected["first"][0])
            self.assertEqual(failed, originals)
            self.assertNotIn(expected["solution"][0], originals | {row["base"]})
            self.assertEqual(set(expected), set(recipe["programs"]))
            for operations in recipe["programs"].values():
                for operation in operations:
                    for piece in [operation, operation.get("undo")]:
                        if piece:
                            self.assertIn("tree", row["pool"][piece["donor"]])
                            self.assertIn(piece["file"], recipe["files"])

    def test_utf8_byte_offsets_undo_and_git(self):
        base = {"x": "éA\n".encode()}
        host = {"x": b"pqBr\n"}
        donors = {"host": host, "part": {"x": b"q\n"}}
        insert = {"file": "x", "donor": "part", "span": [0, 1], "into": [2, 2]}
        edit = {"file": "x", "donor": "host", "span": [0, 4], "into": [2, 3], "undo": insert}
        answer = reconstruct(base, donors, [edit])
        self.assertEqual(answer, {"x": "épBr\n".encode()})
        self.assertEqual(reconstruct(base, donors, [edit], "host"), base)
        self.assertEqual(reconstruct(base, donors, [edit], "part"), {"x": "épqBr\n".encode()})
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            put(root, base)
            apply(root, export(base, answer), base)
            self.assertEqual(files(root, base), answer)
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            reconstruct(base, {**donors, "host": {"x": b"qqBr\n"}}, [edit])
        with self.assertRaisesRegex(ValueError, "interval"):
            reconstruct(base, donors, [{**edit, "span": [-2, 2]}])
        with self.assertRaisesRegex(ValueError, "interval"):
            reconstruct(base, donors, [edit, edit])
