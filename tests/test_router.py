import unittest
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from types import SimpleNamespace
from unittest.mock import Mock

from cueglide.core import Target
from cueglide.guidance import STOP
from cueglide.ultron import install


def make_host():
    host = SimpleNamespace(reply_events=Mock(side_effect=AssertionError("fallback")))

    def stream(conv, messages):
        return (x for x in host.reply_events(conv, messages) if isinstance(x, str))

    host.reply_stream = stream
    host.reply = Mock(side_effect=lambda c, m: ("".join(host.reply_stream(c, m)), False))
    return host


class RouterTests(unittest.TestCase):
    def assert_rejected(self, host):
        original = host.reply_events
        with self.assertRaisesRegex(RuntimeError, "응답 경로") as error:
            install(host)
        self.assertNotIn("private", str(error.exception))
        self.assertIs(host.reply_events, original)
        original.assert_not_called()

    def test_both_probes_then_real_request(self):
        host = make_host()
        ask = install(host)
        empty, success = host.reply.call_args_list
        self.assertEqual(empty.args[1], [{"role": "user", "content": ""}])
        self.assertTrue(success.args[1][0]["content"])
        self.assertNotEqual(empty.args[0], success.args[0])
        target = Target("real", "알림", "Button", (1, 2, 30, 40))
        self.assertEqual(ask("알림", lambda: [target]).rows, [target])
        self.assertEqual(list(host.reply_events(*success.args)), [STOP])

    def test_system_prefix(self):
        host = make_host()
        stream = host.reply_stream
        prefix = [{"role": "system", "content": ""}]
        host.reply_stream = lambda c, m: stream(c, prefix + m)
        self.assert_rejected(host)
        self.assertEqual(host.reply.call_count, 2)

    def test_worker_even_with_copied_context(self):
        with ThreadPoolExecutor(max_workers=1) as pool:
            for inherit in (False, True):
                with self.subTest(inherit=inherit):
                    host = make_host()
                    reply = host.reply.side_effect

                    def dispatch(c, m, inherit=inherit, reply=reply):
                        if inherit:
                            return pool.submit(copy_context().run, reply, c, m).result()
                        return pool.submit(reply, c, m).result()

                    host.reply.side_effect = dispatch
                    self.assert_rejected(host)
                    self.assertEqual(host.reply.call_count, 2)

    def test_interrupted_probe_restores_handler(self):
        host = make_host()
        original = host.reply_events
        host.reply.side_effect = [(STOP, False), KeyboardInterrupt()]
        with self.assertRaises(KeyboardInterrupt):
            install(host)
        self.assertIs(host.reply_events, original)

    def test_failure_restores_handler_at_either_stage(self):
        for responses in (
            [("other", False)],
            [OSError("private")],
            [(STOP, False), OSError("private")],
            [(STOP, False), (STOP, False)],
        ):
            with self.subTest(responses=responses):
                host = make_host()
                host.reply.side_effect = responses
                self.assert_rejected(host)
