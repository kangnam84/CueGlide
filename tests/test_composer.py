"""Composer logic with fakes: no window, key injection or microphone."""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from cueglide import composer


class FakeText:
    def __init__(self, parent, **options):
        self.options = {"state": "normal", **options}
        self.value = ""
        self.dirty = False
        self.binds = {}
        self.next, self.prev = Mock(), Mock()

    def bind(self, name, callback):
        self.binds[name] = callback

    def get(self, *_):
        return self.value

    def insert(self, _, value):
        self.value += value
        self.dirty = True

    def delete(self, *_):
        self.value = ""
        self.dirty = True

    def cget(self, name):
        return self.options[name]

    def configure(self, **options):
        self.options.update(options)

    def edit_modified(self, value=None):
        if value is None:
            return self.dirty
        self.dirty = value

    def edit_reset(self):
        pass

    def mark_set(self, *_):
        pass

    def see(self, _):
        pass

    def winfo_id(self):
        return 7

    def tk_focusNext(self):
        return self.next

    def tk_focusPrev(self):
        return self.prev


class FakeVar:
    def __init__(self, value=""):
        self.value = value
        self.traces = {}

    def get(self):
        return self.value

    def set(self, value):
        self.value = value
        for callback in list(self.traces.values()):
            callback()

    def trace_add(self, _, callback):
        name = f"trace{len(self.traces)}"
        self.traces[name] = callback
        return name

    def trace_remove(self, _, name):
        del self.traces[name]


class ComposerTests(unittest.TestCase):
    def setUp(self):
        for target, name, value in (
            (composer.tk, "Text", FakeText),
            (composer, "composing", Mock(return_value=False)),
            (composer, "enter_down", Mock(return_value=False)),
        ):
            patcher = patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.var = FakeVar()
        self.send = Mock()
        self.text = composer.make_entry(None, self.var, self.send)

    def fire(self, name, state=0, keycode=13):
        return self.text.binds[name](SimpleNamespace(state=state, keycode=keycode))

    def test_style(self):
        for name, value in {
            "height": 2,
            "width": 1,
            "font": ("Malgun Gothic", -16),
            "bg": "#FFFFFF",
            "fg": "#102648",
        }.items():
            self.assertEqual(self.text.options[name], value)

    def test_both_enter_keys_send_once_until_release(self):
        self.var.set("안녕")
        for count, name in enumerate(("Return", "KP_Enter"), 1):
            for _ in range(3):
                self.assertEqual(self.fire(f"<KeyPress-{name}>"), "break")
            self.assertEqual(self.send.call_count, count)
            self.fire(f"<KeyRelease-{name}>")

    def test_send_sees_latest_text(self):
        self.text.insert("end", "방금 입력")
        seen = []
        self.send.side_effect = lambda: seen.append(self.var.get())
        self.fire("<KeyPress-Return>")
        self.assertEqual(seen, ["방금 입력"])

    def test_shift_enter_uses_native_newline(self):
        self.var.set("안녕")
        for name in ("Return", "KP_Enter"):
            self.assertIsNone(self.fire(f"<KeyPress-{name}>", state=1))
        self.send.assert_not_called()

    def test_blank_or_disabled_never_sends(self):
        for value in ("", " \n\t "):
            self.var.set(value)
            self.assertEqual(self.fire("<KeyPress-Return>"), "break")
            self.fire("<KeyRelease-Return>")
        self.var.set("안녕")
        self.text.configure(state="disabled")
        self.fire("<KeyPress-Return>")
        self.send.assert_not_called()

    def test_active_composition_blocks_enter(self):
        self.var.set("안녕")
        composer.composing.return_value = True
        self.assertEqual(self.fire("<KeyPress-Return>"), "break")
        composer.composing.return_value = False
        self.fire("<KeyPress-Return>")
        self.send.assert_not_called()
        self.fire("<KeyRelease-Return>")
        self.fire("<KeyPress-Return>")
        self.send.assert_called_once_with()

    def test_enter_forwarded_after_ime_commit_is_blocked(self):
        self.var.set("안녕")
        composer.enter_down.return_value = True
        self.fire("<KeyPress>", keycode=229)
        self.fire("<KeyPress-Return>")
        self.send.assert_not_called()
        self.fire("<KeyRelease-Return>")
        self.fire("<KeyPress-Return>")
        self.send.assert_called_once_with()

    def test_ordinary_ime_letter_does_not_block_next_enter(self):
        self.var.set("안녕")
        self.fire("<KeyPress>", keycode=229)
        self.fire("<KeyPress-Return>")
        self.send.assert_called_once_with()

    def test_focus_return_tracks_enter_from_dialog(self):
        self.var.set("안녕")
        composer.enter_down.return_value = True
        self.fire("<FocusIn>")
        self.fire("<KeyPress-Return>")
        self.send.assert_not_called()
        composer.enter_down.return_value = False
        self.fire("<FocusIn>")
        self.fire("<KeyPress-Return>")
        self.send.assert_called_once_with()

    def test_two_way_sync_and_cleanup(self):
        self.var.set("첫 줄\n둘째 줄")
        self.assertEqual(self.text.value, "첫 줄\n둘째 줄")
        self.text.insert("end", "!")
        self.fire("<<Modified>>")
        self.assertEqual(self.var.get(), "첫 줄\n둘째 줄!")
        self.assertFalse(self.text.dirty)
        self.var.set("")
        self.assertEqual(self.text.value, "")
        self.fire("<Destroy>")
        self.assertEqual(self.var.traces, {})

    def test_initial_value(self):
        text = composer.make_entry(None, FakeVar("초안"), self.send)
        self.assertEqual(text.value, "초안")

    def test_tab_moves_focus_without_inserting(self):
        self.assertEqual(self.fire("<Tab>"), "break")
        self.text.next.focus_set.assert_called_once_with()
        self.assertEqual(self.fire("<Shift-Tab>"), "break")
        self.text.prev.focus_set.assert_called_once_with()
        self.assertEqual(self.text.value, "")


class ImeTests(unittest.TestCase):
    def test_composition_length_and_context_release(self):
        for length, expected in ((2, True), (0, False), (-1, False)):
            imm = Mock()
            imm.ImmGetContext.return_value = 99
            imm.ImmGetCompositionStringW.return_value = length
            with (
                patch.object(composer.sys, "platform", "win32"),
                patch.object(composer.c, "WinDLL", return_value=imm, create=True),
            ):
                self.assertIs(composer.composing(7), expected)
            imm.ImmReleaseContext.assert_called_once_with(7, 99)

    def test_missing_context_or_api(self):
        imm = Mock()
        imm.ImmGetContext.return_value = None
        with patch.object(composer.sys, "platform", "win32"):
            with patch.object(composer.c, "WinDLL", return_value=imm, create=True):
                self.assertFalse(composer.composing(7))
            with patch.object(composer.c, "WinDLL", side_effect=OSError, create=True):
                self.assertFalse(composer.composing(7))
                self.assertFalse(composer.enter_down())


if __name__ == "__main__":
    unittest.main()
