"""No real Tk windows, keyboard input or microphone access."""

import ctypes as c
import os
import tkinter as tk
import unittest
from unittest.mock import Mock, patch

from cueglide import voice


class VoiceTests(unittest.TestCase):
    def setUp(self):
        self.user = self.enterContext(patch.object(voice, "_api")).return_value
        self.user.GetAncestor.return_value = 42
        self.user.GetForegroundWindow.return_value = 42
        self.user.GetAsyncKeyState.return_value = 0
        self.pid = os.getpid()

        def owner(hwnd, pid):
            c.cast(pid, c.POINTER(voice.w.DWORD))[0] = self.pid
            return 7

        self.user.GetWindowThreadProcessId.side_effect = owner
        self.user.SendInput.return_value = 4
        self.entry = Mock(spec=tk.Entry)
        self.entry.winfo_viewable.return_value = True
        self.entry.winfo_id.return_value = 123
        self.entry.cget.return_value = "normal"
        self.entry.focus_get.return_value = self.entry

    def blocked(self):
        with self.assertRaisesRegex(RuntimeError, "[가-힣]"):
            voice.start(self.entry)
        self.user.SendInput.assert_not_called()

    def keys(self):
        result = []
        for call in self.user.SendInput.call_args_list:
            count, batch, size = call.args
            self.assertEqual(count, len(batch))
            self.assertEqual(size, c.sizeof(voice._Input))
            self.assertTrue(all(event.kind == 1 for event in batch))
            result.append([(e.payload.key.vk, e.payload.key.flags) for e in batch])
        return result

    def test_only_win_h(self):
        voice.start(self.entry)
        self.user.GetAncestor.assert_called_with(123, 2)
        self.assertEqual(self.keys(), [[(91, 1), (72, 0), (72, 2), (91, 3)]])
        self.entry.event_generate.assert_not_called()
        self.entry.focus_set.assert_not_called()

    def test_foreign_process(self):
        self.pid += 1
        self.blocked()

    def test_focus_changes(self):
        self.entry.focus_get.side_effect = [self.entry, self.entry, None]
        self.blocked()

    def test_foreground_changes(self):
        self.user.GetForegroundWindow.side_effect = [42, 42, 99]
        self.blocked()

    def test_unavailable_entry(self):
        self.entry.cget.return_value = "readonly"
        self.blocked()
        self.entry.winfo_viewable.return_value = False
        self.blocked()
        self.entry.winfo_viewable.side_effect = tk.TclError()
        self.blocked()

    def test_held_keys_and_mouse(self):
        for held in (1, 16, 17, 18, 72, 91, 92, 65, 254):
            with self.subTest(held=held):
                self.user.GetAsyncKeyState.side_effect = lambda vk, held=held: (
                    -32768 if vk == held else 0
                )
                self.blocked()

    def test_key_pressed_during_check(self):
        self.user.GetAsyncKeyState.side_effect = [0] * 254 + [0x8000]
        self.blocked()

    def test_busy(self):
        with voice._lock:
            self.blocked()

    def test_partial_send_only_releases_outstanding_keys(self):
        for count, releases in enumerate(
            ([], [(91, 3)], [(72, 2), (91, 3)], [(91, 3)])
        ):
            with self.subTest(count=count):
                self.user.SendInput.reset_mock()
                self.user.SendInput.side_effect = [count, len(releases)]
                with self.assertRaisesRegex(RuntimeError, "[가-힣]"):
                    voice.start(self.entry)
                self.assertEqual(self.keys()[1:], [releases] if releases else [])

    def test_release_failure(self):
        self.user.SendInput.side_effect = [2, 0]
        with self.assertRaisesRegex(RuntimeError, "키 해제"):
            voice.start(self.entry)
        self.assertEqual(len(self.keys()), 2)
