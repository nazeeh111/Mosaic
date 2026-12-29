"""Overridden hooks turn plausible changes into dead code."""

import unittest

from mosaic.edits import Space
from mosaic.engine import solve
from mosaic.propagation import proposals

BASE = """class Stream:
    active = True

    def send(self, queue):
        queue.append("first")
        self.attach(queue)
        return queue

    def attach(self, queue):
        pass
"""

GUARDED = 'if self.active:\n            queue.append("header")'
PLAIN = 'queue.append("header")'


def versions(fragments, original=BASE):
    return [{"stream.py": original.replace("pass", fragment)} for fragment in fragments]


def observe(tree, role):
    namespace = {}
    exec(tree["stream.py"], namespace)  # noqa: S102 - local test fixture

    class Custom(namespace["Stream"]):
        def attach(self, queue):
            queue.append("payload")

    server = Custom()
    on = server.send([])
    server.active = False
    off = server.send([])
    return {
        "passed": int(on == ["first", "header", "payload"]) + 2 * int(off == ["first", "payload"])
    }


class HookTests(unittest.TestCase):
    def test_transfer_precedes_dispatch_and_preserves_guard(self):
        base = {"stream.py": BASE}
        workers = versions([PLAIN, GUARDED])
        for order in (workers, list(reversed(workers))):
            s = Space(base, order, propagate=True)
            result = solve(s, ["publish", "disabled"], observe, budget=1)
            self.assertEqual(result["status"], "recovered")
            choice = result["trace"][-1]["decision"]
            self.assertEqual(choice["arm"], "hook")
            self.assertEqual(set(choice["voters"]), set(s.originals))
            source = s.inputs(result["winner"])
            self.assertEqual(s.render(source), workers[1])
            self.assertIn("pass", s.render(result["winner"])["stream.py"])
            for old in (Space(base, order), Space(base, order, propagate=True, hooks=False)):
                self.assertIsNone(solve(old, ["publish", "disabled"], observe, budget=1)["winner"])

    def test_abstain_without_same_literal_binding_and_receiver(self):
        for text, alternate in (
            (BASE, 'queue.append("other")'),
            (BASE, "queue.append(value)"),
            (BASE, 'other.append("header")'),
            (BASE, 'if self.other:\n            queue.append("header")'),
            (BASE.replace("self.attach(queue)", "self.attach(copy)"), GUARDED),
            (BASE.replace('queue.append("first")', 'queue.push("first")'), GUARDED),
            (BASE + "    def other(self, queue):\n        return self.attach(queue)\n", GUARDED),
            (BASE.replace("return queue", "if queue: self.attach(queue)"), GUARDED),
            (
                BASE.replace(
                    "self.attach(queue)", "self.attach(queue)\n        self.attach(queue)"
                ),
                GUARDED,
            ),
        ):
            s = Space({"stream.py": text}, versions([PLAIN, alternate], text), propagate=True)
            self.assertNotIn("hook", [site["kind"] for site in s.propagated.values()])

    def test_keep_hook_empty_during_fallback_and_at_end_of_file(self):
        for text in (BASE, BASE.rstrip(), BASE.replace("\n", "\r\n")):
            workers = versions([PLAIN, GUARDED], text)
            s = Space({"stream.py": text}, workers, propagate=True)
            moves = [b for b, site in s.propagated.items() if site["kind"] == "hook"]
            self.assertEqual(len(moves), 2)
            for b in moves:
                self.assertTrue(s.valid(b))
                self.assertTrue(s.parses(b))
                for donor in s.originals:
                    self.assertFalse(s.valid(b | donor))
            self.assertEqual(observe(s.render(moves[0]), "search")["passed"], 3)

    def test_cannot_move_and_synthesize_another_registration(self):
        first = 'if self.active:\n            queue.append(\n                "header", x=1, y=2)'
        second = 'queue.append(\n            "header", x=2, y=1\n        )'
        s = Space({"stream.py": BASE}, versions([first, second]), propagate=True)
        synthesized = [b for b, site in s.propagated.items() if site["kind"] == "align"]
        moves = [b for b, site in s.propagated.items() if site["kind"] == "hook"]
        self.assertTrue(synthesized and moves)
        for b in moves:
            for other in synthesized:
                self.assertFalse(s.valid(b | other))

    def test_unknown_can_never_motivate_a_hook(self):
        s = Space({"stream.py": BASE}, versions([PLAIN, GUARDED]), propagate=True)
        a, b = s.originals
        self.assertEqual(list(proposals(s, {0: 1, a: 2, b: 1}, {a: 2}, 3)), [])
        self.assertEqual(list(proposals(s, {0: 0, a: 1}, {}, 3)), [])
