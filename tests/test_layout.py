"""Opt-in Windows Tk layout checks. No input events or model requests."""

import os
import sys
import unittest
from unittest.mock import Mock, patch


@unittest.skipUnless(
    sys.platform == "win32" and os.environ.get("DOKKAEBI_LAYOUT_TEST") == "1",
    "Requires Windows and DOKKAEBI_LAYOUT_TEST=1",
)
class WindowsLayout(unittest.TestCase):
    def setUp(self):
        import tkinter as tk

        from cueglide import windows
        from cueglide.__main__ import App

        self.enterContext(
            patch.object(windows, "list_windows", return_value=[(7, "연습 창")])
        )
        self.root = tk.Tk()
        self.addCleanup(self.root.destroy)
        self.app = App(self.root)
        self.app.memory = Mock()
        self.app.memory.history.return_value = []
        self.app.memory.names.return_value = []

    def test_app(self):
        self.root.update()
        self.assertFalse(self.app.combo.winfo_ismapped())
        self.assertFalse(self.app.move_button.winfo_ismapped())
        self.assertTrue(self.app.welcome.winfo_ismapped())
        self.app.show_tools()
        self.check_layout(
            self.root, self.app, ("combo", "entry", "list", "log", "move_button")
        )

    def test_desk(self):
        from cueglide.desk import Desk

        desk = Desk(self.app)
        self.root.withdraw()
        self.check_layout(
            desk.window, desk, ("combo", "entry", "steps", "arm_btn", "log", "names")
        )

    def test_sessions(self):
        self.app.memory = self.app.sessions[0]
        for name in ("첫째", "둘째", "셋째"):
            if self.app.memory.history():
                self.app.new_session()
            self.app.memory.add("user", name)
            self.app.transcript()
        self.assertEqual(len(self.app.sessions), 3)
        for session, name in zip(
            self.app.sessions, ("셋째", "둘째", "첫째"), strict=True
        ):
            self.app.switch_session(session)
            self.root.update()
            self.assertEqual(self.app.log.get("1.0", "end").strip(), "나\n" + name)
            self.assertFalse(self.app.welcome.winfo_ismapped())

    def test_approval(self):
        from cueglide.core import Target
        from cueglide.desk import Desk
        from cueglide.tasks import parse
        from cueglide.workflow import Workflow

        self.app.ring = Mock()
        target = Target("a", "모양", "Button", (1, 2, 21, 32))
        self.app.combo.current(0)
        self.root.geometry("920x640")
        self.root.update()
        self.app.rows = [target]
        self.app.list.insert("end", "모양")
        self.app.list.selection_set(0)
        self.app.preview(True)
        self.check_approval(self.app, self.root)
        desk = Desk(self.app)
        self.root.withdraw()
        desk.flow = Workflow(parse("모양"))
        desk.target = target
        desk.hwnd = 7
        with patch.object(desk, "bound", return_value=True):
            desk.arm()
        self.check_approval(desk, desk.window)

    def check_approval(self, view, window):
        window.update()
        self.check_bounds(view.confirm, window)
        self.assertIn("15초", view.status.get())
        self.assertIn("모양", view.status.get())
        self.assertIn("연습 창", view.status.get())
        self.assertFalse(window.tk.getboolean(view.confirm.cget("takefocus")))
        view.cancel()
        window.update()
        self.assertFalse(view.confirm.winfo_ismapped())
        self.assertIsNone(view.pending.item)

    def check_layout(self, window, view, fields):
        for percent in (100, 125, 150):
            window.tk.call("tk", "scaling", percent * 96 / 7200)
            self.check_sizes(window, view, fields)

    def check_sizes(self, window, view, fields):
        for size in ((920, 640), (1100, 720)):
            window.geometry(f"{size[0]}x{size[1]}")
            window.update()
            with self.subTest(size=size, widget="window"):
                self.assertTrue(window.winfo_viewable())
                self.assertEqual((window.winfo_width(), window.winfo_height()), size)
            with self.subTest(size=size, widget="confirm"):
                self.assertFalse(
                    view.confirm.winfo_ismapped(), "승인 전 확인 버튼 노출"
                )

            widgets = {getattr(view, name): name for name in fields}
            # Include anonymous action buttons even if packing ran out of space.
            pending = window.winfo_children()
            while pending:
                child = pending.pop()
                if child.winfo_toplevel() != window or child in (
                    view.confirm,
                    view.approve,
                    view.stop,
                    getattr(view, "welcome", None),
                ):
                    continue
                if child.winfo_class() in ("Button", "TButton"):
                    widgets.setdefault(child, child.cget("text"))
                pending.extend(child.winfo_children())
            for widget, name in widgets.items():
                with self.subTest(size=size, widget=name):
                    self.check_bounds(widget, window)

    def check_bounds(self, widget, window):
        self.assertTrue(widget.winfo_viewable())
        width, height = widget.winfo_width(), widget.winfo_height()
        if widget.winfo_class() in ("Text", "Listbox"):
            # Resizable panes may shrink below their preferred row count.
            from tkinter.font import Font

            font = Font(root=window, font=widget.cget("font"))
            self.assertGreaterEqual(height, font.metrics("linespace") + 4)
            self.assertGreaterEqual(width, font.measure("가" * 10))
        else:
            self.assertGreaterEqual(width, widget.winfo_reqwidth())
            self.assertGreaterEqual(height, widget.winfo_reqheight())

        parent = widget.master
        while True:
            x = widget.winfo_rootx() - parent.winfo_rootx()
            y = widget.winfo_rooty() - parent.winfo_rooty()
            self.assertGreaterEqual(x, 0, str(parent))
            self.assertGreaterEqual(y, 0, str(parent))
            self.assertLessEqual(x + width, parent.winfo_width(), str(parent))
            self.assertLessEqual(y + height, parent.winfo_height(), str(parent))
            if parent == window:
                break
            parent = parent.master
