import os
import subprocess
import sys
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from cueglide.core import Target
from cueglide.guidance import ERROR, STOP, UNKNOWN, guide
from cueglide.ultron import install


class Responses(unittest.TestCase):
    def test_incompatible_host(self):
        host = SimpleNamespace(
            reply=Mock(return_value=("other", False)),
            reply_events=Mock(),
            reply_stream=Mock(),
        )
        with self.assertRaises(RuntimeError):
            install(host)
        self.assertEqual(host.reply.call_args.args[1][0]["content"], "")

    def test_explanation_and_next_step(self):
        target = Target("a", "저장", "Button", (0, 0, 100, 30))
        for query, rows, reason, action in [
            ("저장", [target], "표시", "확인"),
            ("저장", [target, target], "2개", "목록"),
            ("저장", [], "좁히지", "목록"),
            ("저장하지 마", [target], "멈췄", "입력"),
        ]:
            answer = guide(query, lambda rows=rows: rows)
            self.assertIn(reason, answer.text)
            self.assertIn(action, answer.text)

    def test_no_fallback_or_stale_approval(self):
        original = Mock(side_effect=AssertionError("pilot"))
        brain = SimpleNamespace(reply_events=original)
        brain.reply_stream = lambda c, m: (
            x for x in brain.reply_events(c, m) if isinstance(x, str)
        )
        brain.reply = lambda c, m: ("".join(brain.reply_stream(c, m)), False)
        ask = install(brain)
        forbidden = Mock(side_effect=AssertionError())
        for query in ("네", "승인", "네", "취소", "저장 말고", "보내지 마"):
            self.assertEqual(ask(query, forbidden, forbidden).text, STOP)
        forbidden.assert_not_called()
        self.assertEqual(ask("알림", list).text, UNKNOWN)
        self.assertEqual(ask("알림", Mock(side_effect=OSError("private"))).text, ERROR)
        self.assertEqual(list(brain.reply_events("foreign", [])), [STOP])
        original.assert_not_called()


@unittest.skipUnless(
    os.getenv("CUEGLIDE_ULTRON_TEST") == "1", "requires OpenUltron and desktop"
)
class OpenUltron(unittest.TestCase):
    def test_ultron_panel(self):
        import tkinter as tk

        from cueglide.__main__ import App, windows

        windows.enable_dpi()
        from ultron.server import ultron_brain

        original = ultron_brain.reply_events
        self.addCleanup(setattr, ultron_brain, "reply_events", original)
        ask = install(ultron_brain)
        self.assertEqual(ask("네", list).text, STOP)
        root = tk.Tk()
        self.addCleanup(root.destroy)
        panel = App(root, ask)
        root.geometry("+620+90")
        root.update()
        proc = subprocess.Popen(
            [
                sys.executable,
                "-c",
                "from cueglide.practice import main; main(testing=True)",
            ],
            stdout=subprocess.PIPE,
            text=True,
        )
        self.addCleanup(proc.stdout.close)
        self.addCleanup(proc.wait, 5)
        self.addCleanup(proc.terminate)
        hwnd, box = map(int, proc.stdout.readline().split())
        panel.refresh()
        panel.combo.current([h for h, _ in panel.windows].index(hwnd))
        panel.query.set("모양")
        panel.find(False)
        until = time.monotonic() + 10
        while not panel.rows and time.monotonic() < until:
            root.update()
            time.sleep(0.03)
        self.assertEqual(len(panel.rows), 1, panel.status.get())
        root.update()
        ring = panel.ring.window
        x, y, *_ = panel.rows[0].rect
        self.assertLess(abs(ring.winfo_rootx() - x + 6), 3)
        self.assertLess(abs(ring.winfo_rooty() - y + 6), 3)
        panel.preview(True)
        panel.cancel()
        self.assertIsNone(panel.pending.item)
        self.assertFalse(windows.user.SendMessageW(box, 0xF0, 0, 0))
        self.assertFalse(panel.rows)
        panel.find(False)
        until = time.monotonic() + 10
        while not panel.rows and time.monotonic() < until:
            root.update()
            time.sleep(0.03)
        self.assertEqual(len(panel.rows), 1, panel.status.get())
        panel.preview(True)
        root.update()
        panel.confirm.invoke()
        panel.confirm.invoke()
        self.assertIn("체크 상태", panel.status.get())
        self.assertEqual(windows.user.SendMessageW(box, 0xF0, 0, 0), 1)
