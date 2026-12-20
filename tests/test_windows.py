"""Opt in on an unlocked Windows desktop. This moves the real pointer once."""

import os
import subprocess
import sys
import time
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import MagicMock, patch


@unittest.skipUnless(sys.platform == "win32", "requires Win32 structure definitions")
class SimulatedDesktop(unittest.TestCase):
    """All Win32 and UIA calls are fakes. Never interact with the real pointer."""

    def setUp(self):
        from cueglide import windows

        self.api = windows
        self.user = self.enterContext(patch.object(windows, "user"))
        self.auto = MagicMock()
        self.enterContext(patch.dict(sys.modules, {"uiautomation": self.auto}))
        self.enterContext(patch.object(windows, "time"))
        windows.time.monotonic.return_value = 0
        self.enterContext(patch.object(windows, "_pid", return_value=1234567))
        self.enterContext(patch.object(windows, "_title", return_value="Example"))
        self.user.GetForegroundWindow.return_value = 11
        self.user.WindowFromPoint.return_value = 12
        self.user.GetAncestor.return_value = 11
        self.user.GetAncestor.side_effect = lambda handle, flag: 11 if flag == 2 else handle
        self.user.GetAsyncKeyState.return_value = 0
        self.user.MonitorFromPoint.return_value = 2
        self.user.SendInput.return_value = 2
        self.user.GetCursorPos.side_effect = self.read_position
        self.auto.ControlFromHandle.return_value = SimpleNamespace(
            NativeWindowHandle=31, ClassName='Chrome_WidgetWin_1',
            ControlTypeName='WindowControl',
            GetWindowPattern=lambda: SimpleNamespace(IsModal=False),
        )
        bounds = windows.w.RECT(-1920, -200, 0, 880)
        self.window = ((11, 1234567, "Example", (-1920, -200, 0, 880), 144), bounds)
        self.enterContext(patch.object(windows, "_window", return_value=self.window))
        self.hit = SimpleNamespace(
            ControlTypeName="CheckBoxControl",
            IsPassword=False,
            IsOffscreen=False,
            IsEnabled=True,
            Name="모양",
            GetRuntimeId=lambda: [1, 2],
            BoundingRectangle=windows.w.RECT(-1800, -100, -1600, -50),
            GetTogglePattern=lambda: SimpleNamespace(ToggleState=0),
        )
        self.auto.ControlFromPoint.return_value = self.hit
        self.target = windows._target(self.hit, self.window)

    @staticmethod
    def read_position(ptr):
        ptr._obj.x, ptr._obj.y = -1700, -75
        return True

    def test_negative_monitor_and_observed_toggle(self):
        def dispatch(*args):
            self.hit.GetTogglePattern = lambda: SimpleNamespace(ToggleState=1)
            return 2

        self.user.SendInput.side_effect = dispatch
        self.assertIn("선택됨", self.api.click(11, self.target))
        self.user.SetCursorPos.assert_called_once_with(-1700, -75)
        self.user.SendInput.assert_called_once()

    def test_no_change_is_not_success(self):
        self.assertIn("확인할 수 없습니다", self.api.click(11, self.target))
        self.user.SendInput.assert_called_once()

    def test_owned_popup_foreground_allows_click_and_observation(self):
        self.user.GetForegroundWindow.return_value = 31
        self.user.GetAncestor.side_effect = lambda handle, flag: 11
        def dispatch(*args):
            self.hit.GetTogglePattern = lambda: SimpleNamespace(ToggleState=1)
            return 2
        self.user.SendInput.side_effect = dispatch
        self.assertIn("선택됨", self.api.click(11, self.target))
        self.user.SetForegroundWindow.assert_not_called()
        self.user.SendInput.assert_called_once()

    def test_owned_popup_from_other_process_is_rejected(self):
        self.user.GetForegroundWindow.return_value = 31
        self.user.GetAncestor.side_effect = lambda handle, flag: 11
        self.api._pid.side_effect = lambda hwnd: 999 if hwnd == 31 else 1234567
        with self.assertRaises(RuntimeError):
            self.api.click(11, self.target)
        self.user.SendInput.assert_not_called()
        self.user.SetForegroundWindow.assert_not_called()

    def test_owned_modal_window_is_rejected(self):
        self.user.GetForegroundWindow.return_value = 31
        self.user.GetAncestor.side_effect = lambda handle, flag: 11
        self.auto.ControlFromHandle.return_value.GetWindowPattern = lambda: SimpleNamespace(IsModal=True)
        with self.assertRaises(RuntimeError):
            self.api.click(11, self.target)
        self.user.SendInput.assert_not_called()

    def test_native_dialog_is_rejected_even_without_modal_pattern(self):
        self.user.GetForegroundWindow.return_value = 31
        self.user.GetAncestor.side_effect = lambda handle, flag: 11
        def class_name(hwnd, buf, length):
            buf.value = '#32770'
            return 6
        self.user.GetClassNameW.side_effect = class_name
        self.assertFalse(self.api._foreground_matches(11, 31))
        self.auto.ControlFromHandle.assert_not_called()

    def test_popup_modality_read_failure_is_rejected(self):
        self.user.GetForegroundWindow.return_value = 31
        self.user.GetAncestor.side_effect = lambda handle, flag: 11
        self.auto.ControlFromHandle.side_effect = RuntimeError('provider unavailable')
        self.assertFalse(self.api._foreground_matches(11, 31))

    def test_owned_popup_without_modality_pattern_is_rejected(self):
        self.user.GetForegroundWindow.return_value = 31
        self.user.GetAncestor.side_effect = lambda handle, flag: 11
        self.auto.ControlFromHandle.return_value.GetWindowPattern = lambda: None
        self.assertFalse(self.api._foreground_matches(11, 31))

    def test_modal_appearing_during_pattern_lookup_prevents_invoke(self):
        self.hit.ControlTypeName = 'HyperlinkControl'
        invoke = MagicMock()
        def get_pattern():
            self.user.GetForegroundWindow.return_value = 31
            self.user.GetAncestor.side_effect = lambda handle, flag: 11
            self.auto.ControlFromHandle.return_value.GetWindowPattern = lambda: SimpleNamespace(IsModal=True)
            return SimpleNamespace(Invoke=invoke)
        self.hit.GetInvokePattern = get_pattern
        target = self.api._target(self.hit, self.window, page=True)
        with self.assertRaises(RuntimeError):
            self.api.click(11, target)
        invoke.assert_not_called()
        self.user.SendInput.assert_not_called()

    def test_nameless_link_uses_text_child_in_page_snapshot(self):
        self.hit.ControlTypeName = 'HyperlinkControl'
        self.hit.Name = ''
        child = SimpleNamespace(ControlTypeName='TextControl', Name='두번째 링크',
                                IsPassword=False, IsOffscreen=False, IsEnabled=True,
                                GetNextSiblingControl=lambda: None)
        self.hit.GetFirstChildControl = lambda: child
        self.hit.GetNextSiblingControl = lambda: None
        self.auto.ControlFromHandle.return_value = SimpleNamespace(
            NativeWindowHandle=11, GetFirstChildControl=lambda: self.hit)
        child.GetFirstChildControl = lambda: None
        self.assertEqual(self.api.snapshot(11, page=True)[0].label, '두번째 링크')
        self.assertEqual(self.api.snapshot(11), [])

    def test_link_prefers_invoke_without_mouse_dispatch(self):
        self.hit.ControlTypeName = 'HyperlinkControl'
        invoke = MagicMock(return_value=True)
        legacy = MagicMock()
        self.hit.GetInvokePattern = lambda: SimpleNamespace(Invoke=invoke)
        self.hit.GetLegacyIAccessiblePattern = legacy
        target = self.api._target(self.hit, self.window, page=True)
        self.api.click(11, target)
        invoke.assert_called_once()
        legacy.assert_not_called()
        self.user.SendInput.assert_not_called()

    def test_link_legacy_action_and_no_retry_after_failure(self):
        self.hit.ControlTypeName = 'HyperlinkControl'
        self.hit.GetInvokePattern = lambda: None
        action = MagicMock(side_effect=RuntimeError('partial action'))
        self.hit.GetLegacyIAccessiblePattern = lambda: SimpleNamespace(DoDefaultAction=action)
        target = self.api._target(self.hit, self.window, page=True)
        with self.assertRaisesRegex(RuntimeError, '일부'):
            self.api.click(11, target)
        action.assert_called_once()
        self.user.SendInput.assert_not_called()

    def test_same_process_other_root_popup_is_rejected(self):
        self.user.GetForegroundWindow.return_value = 31
        self.user.GetAncestor.side_effect = lambda handle, flag: 77 if flag == 3 else 11
        with self.assertRaises(RuntimeError):
            self.api.click(11, self.target)
        self.user.SendInput.assert_not_called()

    def test_owned_popup_does_not_relax_hit_surface(self):
        self.user.GetForegroundWindow.return_value = 31
        self.user.GetAncestor.side_effect = lambda handle, flag: 11 if flag == 3 else 77
        with self.assertRaises(RuntimeError):
            self.api.click(11, self.target)
        self.user.SendInput.assert_not_called()

    def test_result_text_never_available_for_a_click_or_generic_snapshot(self):
        self.hit.ControlTypeName = "TextControl"
        self.hit.Name = "배송 준비중"
        self.assertIsNone(self.api._target(self.hit, self.window))
        self.assertIsNone(self.api._target(self.hit, self.window, expected="배송"))
        text = self.api._target(self.hit, self.window, expected="배송 준비중")
        self.assertEqual(text.role, "Text")
        with self.assertRaises(RuntimeError):
            self.api.click(11, text)
        self.user.SendInput.assert_not_called()

    def test_unrelated_focus_cannot_be_stolen(self):
        self.user.GetForegroundWindow.return_value = 31
        self.assertRaises(RuntimeError, self.api.click, 11, self.target)
        self.user.SetForegroundWindow.assert_not_called()
        self.user.SetCursorPos.assert_not_called()
        self.user.SendInput.assert_not_called()

    def test_hover_reveals_overlay(self):
        self.user.GetAncestor.side_effect = [11, 11, 55]
        self.assertRaises(RuntimeError, self.api.click, 11, self.target)
        self.user.SetCursorPos.assert_called_once()
        self.user.SendInput.assert_not_called()

    def test_expiry_during_validation(self):
        self.api.time.monotonic.side_effect = [14, 14, 14.5, 15]
        self.assertRaises(RuntimeError, self.api.click, 11, self.target, deadline=15)
        self.user.SetCursorPos.assert_called_once()
        self.user.SendInput.assert_not_called()

    def test_slow_provider_expires_even_with_time_on_approval(self):
        self.api.time.monotonic.side_effect = [0, 0, 3]
        self.assertRaises(RuntimeError, self.api.click, 11, self.target, deadline=15)
        self.user.SetCursorPos.assert_not_called()
        self.user.SendInput.assert_not_called()

    def test_user_motion_while_reading_is_not_overwritten(self):
        def moved(ptr):
            self.read_position(ptr)
            ptr._obj.x += 1
            return True

        def inspect(*_):
            self.user.GetCursorPos.side_effect = moved
            return self.hit

        self.auto.ControlFromPoint.side_effect = inspect
        self.assertRaisesRegex(RuntimeError, "포인터", self.api.click, 11, self.target)
        self.user.SetCursorPos.assert_not_called()
        self.user.SendInput.assert_not_called()

    def test_focus_lost_during_final_lookup(self):
        self.user.GetForegroundWindow.side_effect = [11, 11, 11, 11, 22]
        self.assertRaisesRegex(RuntimeError, "포커스", self.api.click, 11, self.target)
        self.user.SetCursorPos.assert_called_once()
        self.user.SendInput.assert_not_called()

    def test_same_name_same_place_different_runtime_id(self):
        self.hit.GetRuntimeId = lambda: [3, 4]
        self.assertRaises(RuntimeError, self.api.click, 11, self.target)
        self.user.SetCursorPos.assert_not_called()
        self.user.SendInput.assert_not_called()

    def test_window_changed_during_final_lookup(self):
        identity, bounds = self.window
        changed = ((*identity[:-1], 192), bounds)
        self.api._window.side_effect = [self.window, self.window, changed]
        self.assertRaises(RuntimeError, self.api.click, 11, self.target)
        self.user.SendInput.assert_not_called()

    def test_busy_click_fails_without_queuing(self):
        def dispatch(*_):
            self.assertRaisesRegex(
                RuntimeError, "처리 중", self.api.click, 11, self.target
            )
            return 2

        self.user.SendInput.side_effect = dispatch
        self.api.click(11, self.target)
        self.user.SendInput.assert_called_once()

    def test_moved_checkbox_is_not_observed_as_success(self):
        def dispatch(*_):
            self.hit.GetTogglePattern = lambda: SimpleNamespace(ToggleState=1)
            self.hit.BoundingRectangle.left += 1
            return 2

        self.user.SendInput.side_effect = dispatch
        self.assertIn("확인할 수 없습니다", self.api.click(11, self.target))
        self.user.SendInput.assert_called_once()

    def test_partial_dispatch_is_reported_without_retry(self):
        self.user.SendInput.return_value = 1
        self.assertRaisesRegex(RuntimeError, "일부", self.api.click, 11, self.target)
        self.user.SendInput.assert_called_once()

    def test_held_key_during_final_lookup(self):
        def inspect(*_):
            self.user.GetAsyncKeyState.side_effect = lambda vk: -1 if vk == 17 else 0
            return self.hit

        self.auto.ControlFromPoint.side_effect = inspect
        self.assertRaises(RuntimeError, self.api.click, 11, self.target)
        self.user.SendInput.assert_not_called()

    def test_monitor_changed_or_missing(self):
        for monitor in (None, 3):
            self.user.MonitorFromPoint.return_value = monitor
            self.assertRaises(RuntimeError, self.api.click, 11, self.target)
        self.user.SetCursorPos.assert_not_called()
        self.user.SendInput.assert_not_called()

    def test_browser_toolbar_only(self):
        self.hit.ControlTypeName = "EditControl"
        root = SimpleNamespace(
            NativeWindowHandle=11,
            ClassName="Chrome_WidgetWin_1",
            ControlTypeName="WindowControl",
        )
        toolbar = SimpleNamespace(
            ControlTypeName="ToolBarControl",
            NativeWindowHandle=0,
            GetParentControl=lambda: root,
        )
        self.hit.GetParentControl = lambda: toolbar
        self.hit.Name = "페이지에서 찾기"
        self.assertIsNone(self.api._target(self.hit, self.window))
        self.hit.Name = "주소 및 검색창"
        self.assertEqual(self.api._target(self.hit, self.window).role, "Edit")
        toolbar.GetParentControl = lambda: SimpleNamespace(
            ControlTypeName="DocumentControl"
        )
        self.assertIsNone(self.api._target(self.hit, self.window))

    def test_page_edit_and_combo_are_opt_in(self):
        for role in ('EditControl', 'ComboBoxControl'):
            self.hit.ControlTypeName = role
            self.hit.GetParentControl = lambda: None
            self.assertIsNone(self.api._target(self.hit, self.window))
            self.assertIsNotNone(self.api._target(self.hit, self.window, page=True))
            for flag in ('IsPassword', 'IsOffscreen'):
                setattr(self.hit, flag, True)
                result = self.api._target(self.hit, self.window, page=True)
                if flag == 'IsPassword' and role == 'EditControl':
                    self.assertTrue(result.protected)
                else:
                    self.assertIsNone(result)
                setattr(self.hit, flag, False)
            self.hit.IsEnabled = False
            self.assertIsNone(self.api._target(self.hit, self.window, page=True))
            self.hit.IsEnabled = True

    def test_combo_snapshot_exposes_collapsed_options_without_expanding(self):
        self.hit.ControlTypeName = 'ComboBoxControl'
        self.hit.Name = '도시'
        self.hit.GetValuePattern = lambda: SimpleNamespace(Value='서울')
        expand = MagicMock()
        self.hit.GetExpandCollapsePattern = expand
        def option(name, sibling=None, **flags):
            return SimpleNamespace(Name=name, ControlTypeName='ListItemControl',
                IsPassword=flags.get('password', False), IsEnabled=flags.get('enabled', True),
                IsOffscreen=True, GetNextSiblingControl=lambda: sibling,
                GetFirstChildControl=lambda: None)
        hidden = option('비밀', password=True)
        disabled = option('제외', hidden, enabled=False)
        second = option('부산', disabled)
        first = option(' 서울 ', second)
        self.hit.GetFirstChildControl = lambda: first
        self.hit.GetNextSiblingControl = lambda: None
        self.auto.ControlFromHandle.return_value = SimpleNamespace(
            NativeWindowHandle=11, GetFirstChildControl=lambda: self.hit)
        targets = self.api.snapshot(11, page=True)
        self.assertEqual(len(targets), 1)
        self.assertEqual(targets[0].aliases, ('서울', '부산'))
        self.assertEqual(targets[0].label, '도시')
        self.assertEqual(targets[0], self.api._target(self.hit, self.window, page=True))
        self.assertEqual(self.api.snapshot(11), [])
        expand.assert_not_called()

    def test_combo_aliases_selection_and_deadline(self):
        node = SimpleNamespace(GetSelectionPattern=lambda: SimpleNamespace(
            GetSelection=lambda: [SimpleNamespace(Name='서울', IsPassword=False, IsEnabled=True)]),
            GetFirstChildControl=MagicMock(return_value=None))
        self.assertEqual(self.api._combo_aliases(node, 5), ('서울',))
        self.api.time.monotonic.return_value = 6
        self.assertEqual(self.api._combo_aliases(node, 5), ())

    def test_label_and_preceding_text_aliases(self):
        self.hit.ControlTypeName = 'EditControl'
        label = SimpleNamespace(Name='이름 입력', IsPassword=False, IsOffscreen=False, ControlTypeName='TextControl')
        self.hit.LabeledBy = label
        self.assertEqual(self.api._target(self.hit, self.window, page=True).aliases, ('이름 입력',))
        self.hit.LabeledBy = None
        self.hit.GetPreviousSiblingControl = lambda: label
        self.assertEqual(self.api._target(self.hit, self.window, page=True).aliases, ('이름 입력',))

    def test_password_snapshot_never_reads_value(self):
        self.hit.ControlTypeName = 'EditControl'
        self.hit.Name = ''
        self.hit.IsPassword = True
        self.hit.LabeledBy = SimpleNamespace(Name='비밀번호 칸', IsPassword=False)
        self.hit.GetValuePattern = MagicMock(side_effect=AssertionError('secret read'))
        self.hit.GetNextSiblingControl = lambda: None
        self.auto.ControlFromHandle.return_value = SimpleNamespace(NativeWindowHandle=11, GetFirstChildControl=lambda: self.hit)
        target, = self.api.snapshot(11, page=True)
        self.assertTrue(target.protected)
        self.assertEqual(target.label, '비밀번호 칸')
        self.hit.GetValuePattern.assert_not_called()

    def selection_fixture(self, names=('서울',), editable=False, mismatch=False):
        self.hit.ControlTypeName = 'ComboBoxControl'
        value = SimpleNamespace(Value='부산', IsReadOnly=not editable)
        value.SetValue = MagicMock(side_effect=lambda text: setattr(value, 'Value', text))
        self.hit.GetValuePattern = lambda: value
        expand = SimpleNamespace(Expand=MagicMock(), Collapse=MagicMock())
        self.hit.GetExpandCollapsePattern = lambda: expand
        options = []
        actions = []
        for index, name in enumerate(names):
            action = MagicMock(side_effect=lambda n=name: None if mismatch else setattr(value, 'Value', n))
            item = SimpleNamespace(**vars(self.hit))
            item.ControlTypeName = 'ListItemControl'
            item.Name = name
            item.IsOffscreen = True
            item.GetRuntimeId = lambda i=index: [8, i]
            item.GetChildren = lambda: []
            item.GetSelectionItemPattern = lambda a=action: SimpleNamespace(Select=a)
            options.append(item); actions.append(action)
        self.hit.GetChildren = lambda: options
        self.auto.ControlFromHandle.return_value = self.hit
        return self.api._target(self.hit, self.window, page=True), value, expand, actions

    def test_select_option_exact(self):
        target, _, expand, actions = self.selection_fixture()
        self.assertEqual(self.api.select_option(11, target, ' 서울 '), {'selected':'서울'})
        actions[0].assert_called_once(); expand.Collapse.assert_called_once()
        self.user.SendInput.assert_not_called()

    def test_select_option_ambiguous(self):
        target, _, expand, actions = self.selection_fixture(('서울', ' 서울 '))
        with self.assertRaisesRegex(RuntimeError, '여러'):
            self.api.select_option(11, target, '서울')
        for action in actions: action.assert_not_called()
        expand.Collapse.assert_called_once()

    def test_select_option_no_match(self):
        target, _, _, _ = self.selection_fixture()
        with self.assertRaisesRegex(RuntimeError, '없습니다'):
            self.api.select_option(11, target, '대구')

    def test_select_option_cancel(self):
        target, _, expand, _ = self.selection_fixture()
        with self.assertRaisesRegex(RuntimeError, '취소'):
            self.api.select_option(11, target, '서울', SimpleNamespace(is_set=lambda: True))
        expand.Expand.assert_not_called()

    def test_select_option_editable(self):
        target, value, _, _ = self.selection_fixture(editable=True)
        self.assertEqual(self.api.select_option(11, target, '대구'), {'selected':'대구'})
        value.SetValue.assert_called_once_with('대구')

    def test_select_option_readback_mismatch(self):
        target, _, expand, _ = self.selection_fixture(mismatch=True)
        with self.assertRaisesRegex(RuntimeError, '다릅니다'):
            self.api.select_option(11, target, '서울')
        expand.Collapse.assert_called_once()

    def test_select_option_owned_dropdown_popup(self):
        target, _, expand, actions = self.selection_fixture()
        popup = SimpleNamespace(NativeWindowHandle=31, ClassName='Chrome_WidgetWin_1',
            ControlTypeName='WindowControl', IsPassword=False,
            GetWindowPattern=lambda: SimpleNamespace(IsModal=False), GetChildren=self.hit.GetChildren)
        self.auto.ControlFromHandle.side_effect = lambda hwnd: popup if hwnd == 31 else self.hit
        self.user.GetAncestor.side_effect = lambda handle, flag: 11
        expand.Expand.side_effect = lambda: setattr(self.user.GetForegroundWindow, 'return_value', 31)
        self.assertEqual(self.api.select_option(11, target, '서울'), {'selected':'서울'})
        actions[0].assert_called_once()
        self.user.SendInput.assert_not_called()

    def test_select_option_cancel_after_expand_collapses_without_selection(self):
        target, _, expand, actions = self.selection_fixture()
        event = SimpleNamespace(cancelled=False)
        event.is_set = lambda: event.cancelled
        expand.Expand.side_effect = lambda: setattr(event, 'cancelled', True)
        with self.assertRaisesRegex(RuntimeError, '취소'):
            self.api.select_option(11, target, '서울', event)
        actions[0].assert_not_called()
        expand.Collapse.assert_called_once()

    def test_hit_text_child_resolves_to_original_parent(self):
        child = SimpleNamespace(ControlTypeName='TextControl', GetParentControl=lambda: self.hit)
        self.auto.ControlFromPoint.return_value = child
        self.api.click(11, self.target)
        self.user.SendInput.assert_called_once()

    def test_unrelated_ancestor_is_rejected(self):
        self.hit.GetRuntimeId = lambda: [9, 9]
        self.hit.GetParentControl = lambda: self.hit
        with self.assertRaises(RuntimeError):
            self.api.click(11, self.target)
        self.user.SendInput.assert_not_called()


@unittest.skipUnless(
    sys.platform == "win32" and os.getenv("CUEGLIDE_LIVE_TEST") == "1",
    "requires an interactive test desktop and explicit consent",
)
class WindowsIntegration(unittest.TestCase):
    def test_native_checkbox(self):
        from benchmark.desktop import wait_for_idle
        from cueglide import windows

        windows.enable_dpi()
        wait_for_idle()
        user = windows.user
        label = "Appearance / 모양"
        fixture_code = "from cueglide.practice import main; main(testing=True)"
        with subprocess.Popen(
            [sys.executable, "-c", fixture_code], stdout=subprocess.PIPE, text=True
        ) as fixture:
            try:
                hwnd, box = map(int, fixture.stdout.readline().split())
                self.assertTrue(any(h == hwnd for h, _ in windows.list_windows()))
                controls = windows.snapshot(hwnd)
                self.assertFalse(
                    any(t.role == "Edit" or t.label == "secret" for t in controls)
                )
                target = next(t for t in controls if t.label == label)
                self.assertEqual(target.role, "CheckBox")
                self.assertEqual(user.SendMessageW(box, 0xF0, 0, 0), 0)  # BM_GETCHECK
                with self.assertRaises(RuntimeError):
                    windows.click(hwnd, replace(target, label="Stale label"))
                with self.assertRaises(RuntimeError):
                    windows.click(hwnd, replace(target, key="Different control"))
                self.assertTrue(user.MoveWindow(box, 40, 100, 175, 55, True))
                with self.assertRaises(RuntimeError):
                    windows.click(hwnd, target)
                self.assertEqual(user.SendMessageW(box, 0xF0, 0, 0), 0)
                current = next(t for t in windows.snapshot(hwnd) if t.label == label)
                result = windows.click(hwnd, current)
                time.sleep(0.2)
                self.assertEqual(user.SendMessageW(box, 0xF0, 0, 0), 1)
                self.assertIn("선택됨", result)
                user.PostMessageW(hwnd, 0x10, 0, 0)  # WM_CLOSE
                self.assertEqual(fixture.wait(timeout=4), 0)
            finally:
                if fixture.poll() is None:
                    fixture.terminate()


if __name__ == "__main__":
    unittest.main()
