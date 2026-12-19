import unittest
from concurrent.futures import ThreadPoolExecutor

from cueglide.core import Pending, Target, matches
from cueglide.planner import parse


class Tests(unittest.TestCase):
    def setUp(self):
        self.a = Target("a", "설정", "Button", (1, 2, 3, 4))
        self.b = Target("b", "설정", "Button", (5, 6, 7, 8))
        self.clock = 0
        self.p = Pending(lambda: self.clock)

    def test_one_shot(self):
        self.p.arm(1, self.a)
        self.assertEqual(self.p.take(1, self.a), self.a)
        with self.assertRaises(ValueError):
            self.p.take(1, self.a)

    def test_parallel_approval_carries_original_expiry(self):
        self.p.arm(1, self.a)
        self.clock = 14

        def confirm(_):
            try:
                return self.p.consume(1, self.a)
            except ValueError:
                return None

        with ThreadPoolExecutor(max_workers=4) as workers:
            accepted = list(filter(None, workers.map(confirm, range(16))))
        self.assertEqual(accepted, [(self.a, 15)])

    def test_cancel_invalidates_preview(self):
        self.p.arm(1, self.a)
        self.p.clear()
        with self.assertRaises(ValueError):
            self.p.consume(1, self.a)

    def test_changed(self):
        for hwnd, target in [(2, self.a), (1, self.b)]:
            self.p.arm(1, self.a)
            with self.assertRaises(ValueError):
                self.p.take(hwnd, target)
            with self.assertRaises(ValueError):
                self.p.take(1, self.a)

    def test_expired(self):
        self.p.arm(1, self.a)
        self.clock = 15
        with self.assertRaises(ValueError):
            self.p.take(1, self.a)

    def test_duplicates(self):
        self.assertEqual(len(matches(" 설정 ", [self.a, self.b])), 2)
        self.assertFalse(matches("", [self.a]))

    def test_model_cannot_supply_an_action(self):
        self.assertEqual(parse('{"id":0}', [self.a]), self.a)
        for text in [
            '{"id":true}',
            '{"id":-1}',
            '{"id":1}',
            '{"id":0,"click":true}',
            "[]",
            "click",
        ]:
            with self.assertRaises(ValueError):
                parse(text, [self.a])
