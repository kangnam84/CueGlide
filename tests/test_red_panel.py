"""Headless panel regressions. Regression checks for cancel and consent."""

import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, patch

from cueglide import __main__ as panel
from cueglide.core import Target
from cueglide.guidance import ERROR, STOP
from cueglide.ultron import install

THEME = Target("a", "모양", "Button", (1, 2, 51, 32))
OTHER = Target("b", "모양", "Button", (1, 42, 51, 72))
QUESTION = "화면 모양 설정 기능"


class Variable:
    def __init__(self):
        self.value = ""
        self.listeners = []

    def get(self):
        return self.value

    def set(self, value):
        self.value = value
        for callback in self.listeners:
            callback()

    def trace_add(self, mode, callback):
        self.listeners.append(callback)


class ListBox(Mock):
    selected = ()

    def selection_set(self, index):
        self.selected = (index,)

    def curselection(self):
        return self.selected

    def delete(self, first, last):
        self.selected = ()


class RedPanel(unittest.TestCase):
    def setUp(self):
        # Exercise the real constructor, including the query trace and bindings.
        tk = SimpleNamespace(
            StringVar=Variable,
            Button=Mock(side_effect=lambda *a, **kw: Mock()),
            Listbox=Mock(side_effect=lambda *a, **kw: ListBox()),
            Label=Mock(),
            Entry=Mock(),
            Text=Mock(),
            Frame=Mock(),
            Canvas=Mock(),
        )
        self.enterContext(
            patch("cueglide.surface.shell", return_value=(Mock(), Mock()))
        )
        self.enterContext(patch("cueglide.surface.tk", tk))
        self.enterContext(patch.object(panel, "make_entry", return_value=Mock()))
        self.root = Mock()
        self.timers = {}
        self.root.after.side_effect = self.schedule
        self.root.after_cancel.side_effect = lambda key: self.timers.pop(key, None)
        self.jobs = []
        self.desktop = Mock()
        self.desktop.list_windows.return_value = [
            (10, "Editor"),
            (20, "CueGlide Practice"),
        ]
        self.desktop.snapshot.return_value = [THEME]
        self.desktop.click.return_value = "done"
        self.selector = Mock(return_value=THEME)
        self.server = SimpleNamespace(base="https://model.invalid")
        self.consent = self.enterContext(
            patch("tkinter.messagebox.askokcancel", return_value=True)
        )
        env = {"CUEGLIDE_BASE_URL": "https://model.invalid", "CUEGLIDE_MODEL": "test"}
        self.enterContext(
            patch.multiple(
                panel,
                tk=tk,
                ttk=MagicMock(),
                Ring=Mock(),
                windows=self.desktop,
                subprocess=Mock(),
                os=SimpleNamespace(environ=env, getenv=env.get),
                planner=SimpleNamespace(
                    choose=self.selector, endpoint=lambda: self.server
                ),
                threading=SimpleNamespace(Thread=self.thread),
                time=SimpleNamespace(monotonic=Mock(return_value=0)),
            )
        )
        self.brain = Mock()
        self.brain.reply_stream.side_effect = lambda c, m: (
            event for event in self.brain.reply_events(c, m) if isinstance(event, str)
        )
        self.brain.reply.side_effect = lambda c, m: (
            "".join(self.brain.reply_stream(c, m)),
            False,
        )
        self.app = panel.App(self.root, install(self.brain))
        self.app.combo.current.side_effect = self.current
        self.current(0)

    def current(self, index=None):
        if index is not None:
            self.index = index
        return self.index

    def thread(self, *, target, daemon):
        return SimpleNamespace(start=lambda: self.jobs.append(target))

    def schedule(self, delay, callback):
        token = object()
        self.timers[token] = (delay, callback)
        return token

    def tick(self, delay):
        for key, (ms, callback) in list(self.timers.items()):
            if ms == delay and key in self.timers:
                del self.timers[key]
                callback()

    def finish(self):
        while self.jobs:
            self.jobs.pop(0)()
        self.tick(70)

    def find(self, query="모양", ai=False):
        self.app.query.set(query)
        self.app.find(ai)
        self.finish()

    def arm(self):
        self.find()
        self.app.preview(True)
        self.assertIsNotNone(self.app.pending.item)

    def test_preview_never_authorizes_and_confirmation_is_single_use(self):
        self.find()
        self.assertEqual(self.app.rows, [THEME])
        self.app.act()
        self.desktop.click.assert_not_called()
        self.arm()
        self.app.act()
        self.app.act()
        self.desktop.click.assert_called_once_with(
            10, THEME, deadline=unittest.mock.ANY
        )
        self.selector.assert_not_called()
        self.consent.assert_not_called()

    def test_pointer_is_explicit_and_never_armed(self):
        self.find()
        self.desktop.move.assert_not_called()
        self.app.move()
        self.app.move()
        self.desktop.move.assert_called_once_with(10, THEME, deadline=15)
        self.desktop.click.assert_not_called()
        self.assertIsNone(self.app.pending.item)
        self.arm()
        self.app.move()
        self.desktop.move.assert_called_once()

    def test_dictation_revokes_click_and_obeys_cancel(self):
        with patch("cueglide.chat.voice.start") as start:
            self.arm()
            self.app.dictate()
            self.assertIsNone(self.app.pending.item)
            self.app.cancel()
            self.tick(200)
            start.assert_not_called()
            self.app.dictate()
            self.tick(200)
            start.assert_called_once_with(self.app.entry)
            self.desktop.move.assert_not_called()
            self.desktop.click.assert_not_called()
            self.selector.assert_not_called()

    def test_browser_requires_current_single_approval(self):
        with patch("cueglide.launch.open_browser", return_value=10) as op:
            self.app.query.set("크롬 열어줘")
            self.app.chat()
            op.assert_not_called()
            self.consent.assert_not_called()
            self.app.query.set("취소")
            self.app.launch_once()
            self.app.query.set("엣지 실행해줘")
            self.app.chat()
            self.tick(15000)
            self.app.launch_once()
            op.assert_not_called()
            self.app.query.set("크롬 열어줘")
            self.app.chat()
            self.app.launch_once()
            self.app.launch_once()
            op.assert_called_once_with("chrome")

    def test_server_changed_and_no_chat_modal(self):
        with (
            patch("cueglide.chat.planner.endpoint", return_value=object()),
            patch.object(self.app, "run") as run,
        ):
            self.app.query.set("도와주세요")
            self.app.chat()
            run.assert_not_called()
            self.consent.assert_not_called()
            self.assertIn("바뀌어", self.app.status.get())

    def test_chat_typing_next_draft_and_explicit_stop(self):
        from cueglide.guidance import Guidance

        with (
            patch("cueglide.chat.planner.endpoint", return_value=self.app.endpoint),
            patch.object(self.app, "run") as run,
        ):
            self.app.query.set("첫 질문")
            self.app.chat()
            self.assertEqual(self.app.memory.history()[0]["content"], "첫 질문")
            token = self.app.epoch
            self.app.query.set("다음 질문")
            self.assertEqual(token, self.app.epoch)
            self.app.stop_chat()
            run.call_args.args[2](Guidance("답변", []))
            self.assertEqual(self.app.query.get(), "다음 질문")
            self.assertEqual(self.app.memory.history()[-1]["content"], "답변")
            self.consent.assert_not_called()
            self.app.chat()
            self.app.cancel()
            self.assertFalse(self.app.waiting)
            self.assertNotEqual(self.app.epoch, token)

    def test_stop_before_snapshot_or_consent(self):
        for query in ("네", "취소", "승인", "모양하지 마"):
            with self.subTest(query=query):
                self.find(query, True)
                self.assertEqual(self.app.status.get(), STOP)
                self.assertFalse(self.app.rows)
        self.desktop.snapshot.assert_not_called()
        self.selector.assert_not_called()
        self.consent.assert_not_called()

    def test_model_consent_is_per_request_and_never_arms(self):
        self.find(QUESTION, True)
        self.selector.assert_called_once_with(QUESTION, [THEME], server=self.server)
        self.assertEqual(self.app.rows, [THEME])
        self.assertIsNone(self.app.pending.item)
        self.app.preview(True)
        self.consent.return_value = False
        self.find(QUESTION, True)
        self.assertEqual(self.consent.call_count, 2)
        self.desktop.snapshot.assert_called_once_with(10)
        self.selector.assert_called_once()
        self.app.act()
        self.desktop.click.assert_not_called()

    def test_router_pending_or_changed_text_discards_rows(self):
        stream = self.brain.reply.side_effect
        for pending in (True, False):

            def reply(c, m, flag=pending):
                text, _ = stream(c, m)
                return (text if flag else "unexpected", flag)

            self.brain.reply.side_effect = reply
            self.find()
            self.assertEqual(self.app.status.get(), ERROR)
            self.assertFalse(self.app.rows)

    def test_cancel_edit_and_expiry_revoke_approval(self):
        for revoke in (
            self.app.cancel,
            lambda: self.app.query.set("삭제"),
            lambda: self.tick(15000),
        ):
            self.arm()
            revoke()
            self.assertIsNone(self.app.pending.item)
            self.app.act()
            self.desktop.click.assert_not_called()

    def test_selection_and_window_race_at_confirmation(self):
        self.desktop.snapshot.return_value = [THEME, OTHER]
        self.find()
        self.app.list.selection_set(0)
        self.app.preview(True)
        self.app.list.selection_set(1)
        self.app.act()
        self.assertIsNone(self.app.pending.item)
        self.desktop.snapshot.return_value = [THEME]
        self.arm()
        self.current(1)
        self.app.act()
        self.desktop.click.assert_not_called()

    def test_old_result_cannot_replace_new_approval(self):
        self.app.query.set("모양")
        self.app.find(False)
        old = self.jobs.pop()
        self.arm()
        approval = self.app.pending.item
        self.desktop.snapshot.return_value = [OTHER]
        old()
        self.tick(70)
        self.assertEqual(self.app.rows, [THEME])
        self.assertEqual(self.app.pending.item, approval)

    def test_cancel_requires_fresh_search_before_rearming(self):
        self.arm()
        self.app.cancel()
        self.app.preview(True)
        self.assertIsNone(self.app.pending.item)

    def test_practice_immediately_revokes_old_approval(self):
        self.arm()
        self.app.practice()
        self.app.act()
        self.desktop.click.assert_not_called()

    def test_cancel_invalidates_delayed_practice(self):
        self.app.practice()
        self.app.cancel()
        self.tick(800)
        self.finish()
        self.desktop.snapshot.assert_not_called()

    def test_edit_during_modal_consent_invalidates_old_question(self):
        def edit(*args):
            self.app.query.set("취소")
            return True

        self.consent.side_effect = edit
        self.find(QUESTION, True)
        self.selector.assert_not_called()
        self.assertFalse(self.app.rows)

    def test_cancel_during_snapshot_prevents_new_model_submission(self):
        self.app.query.set(QUESTION)
        self.app.find(True)

        # Interleave UI cancellation before the worker returns from snapshot.
        def snapshot(hwnd):
            self.app.cancel()
            return [THEME]

        self.desktop.snapshot.side_effect = snapshot
        self.finish()
        self.assertFalse(self.app.rows)
        self.selector.assert_not_called()

    def test_cancel_during_idle_flush_prevents_dispatch(self):
        self.arm()
        self.root.update_idletasks.side_effect = self.app.cancel
        self.app.act()
        self.desktop.click.assert_not_called()
