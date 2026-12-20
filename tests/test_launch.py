"""No desktop access or browser processes."""

import ctypes as c
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from cueglide import launch


class Requests(unittest.TestCase):
    def test_standard_install_only(self):
        shell = Mock()
        base = Path.cwd() / "Program Files"

        def folder(hwnd, code, token, flags, buf):
            self.assertIn(code, (0x26, 0x2A))
            buf.value = str(base)
            return 0

        shell.SHGetFolderPathW.side_effect = folder
        with (
            patch.object(launch.c, "WinDLL", create=True, return_value=shell),
            patch.object(Path, "is_file", return_value=True),
            patch.object(Path, "resolve") as resolve,
        ):
            resolve.return_value = base / "Google/Chrome/Application/chrome.exe"
            self.assertEqual(launch._installed("chrome"), resolve.return_value)
            resolve.return_value = base / "Other/chrome.exe"
            with self.assertRaises(RuntimeError):
                launch._installed("chrome")

    def test_spoken_punctuation(self):
        self.assertEqual(launch.parse("크롬을 열어 줘."), "chrome")
        self.assertEqual(launch.parse("엣지를 실행해 주세요."), "edge")

    def test_direct_only(self):
        for word, name in (("크롬", "chrome"), ("엣지", "edge")):
            for verb in ("열어줘", "실행해줘", "열어 줘", "실행해 줘"):
                self.assertEqual(launch.parse(f"{word} {verb}"), name)
        for text in (
            "크롬",
            "chrome 열어줘",
            "크롬 열어줘?",
            "크롬 열어줘\n엣지 열어줘",
            "크롬 열어줘 https://example.org",
            "엣지 실행해줘 --flag",
            "크롬 열어주지 마",
            None,
        ):
            self.assertIsNone(launch.parse(text))

    def test_process_image_and_close(self):
        desktop = launch._Desktop.__new__(launch._Desktop)
        desktop.user = Mock()
        desktop.kernel = Mock()
        path = Path("C:/Program Files/Google/Chrome/Application/chrome.exe")

        def kind(hwnd, buf, size):
            buf.value = "Chrome_WidgetWin_1"

        def pid(hwnd, out):
            c.cast(out, c.POINTER(launch.w.DWORD))[0] = 75
            return 1

        def image(handle, flags, buf, size):
            buf.value = str(binary)
            return True

        desktop.user.GetClassNameW.side_effect = kind
        desktop.user.GetWindowThreadProcessId.side_effect = pid
        desktop.kernel.QueryFullProcessImageNameW.side_effect = image
        binary = Path("C:/Temp/chrome.exe")
        self.assertIsNone(desktop.owner(5, path))
        binary = path
        self.assertEqual(desktop.owner(5, path), 75)
        self.assertEqual(desktop.kernel.CloseHandle.call_count, 2)


class LaunchTests(unittest.TestCase):
    def setUp(self):
        self.popen = self.enterContext(patch.object(launch.subprocess, "Popen"))
        self.installed = self.enterContext(patch.object(launch, "_installed"))
        self.path = Path("C:/Program Files/Microsoft/Edge/Application/msedge.exe")
        self.installed.return_value = self.path
        self.desktop = self.enterContext(patch.object(launch, "_Desktop")).return_value
        self.desktop.windows.return_value = []
        self.desktop.user.GetForegroundWindow.return_value = 12
        self.desktop.user.IsIconic.return_value = False
        self.desktop.owner.return_value = 77
        self.popen.return_value.pid = 77
        self.popen.return_value.poll.return_value = None
        self.enterContext(
            patch.object(launch.time, "monotonic", side_effect=[0, 1, 20])
        )
        self.enterContext(patch.object(launch.time, "sleep"))
        self.profile = Mock(spec=Path)
        self.profile.parts = ("profile",)
        self.profile.resolve.return_value = self.profile
        self.profile.iterdir.return_value = []

    def test_reuse(self):
        self.desktop.windows.return_value = [8, 12]
        self.desktop.owner.side_effect = [None, 77, 77, 77, 77]
        self.assertEqual(launch.open_browser("edge"), 12)
        self.desktop.focus.assert_called_once_with(12)
        self.popen.assert_not_called()

    def test_existing_window_not_focused(self):
        self.desktop.windows.return_value = [8]
        with self.assertRaises(RuntimeError):
            launch.open_browser("edge")
        self.popen.assert_not_called()

    def test_fixed_executable_only(self):
        self.assertEqual(launch.open_browser("edge"), 12)
        self.popen.assert_called_once_with([str(self.path)], shell=False)
        self.desktop.owner.assert_called_with(12, self.path)

    def test_reject_arguments(self):
        for name in ("edge --flag", "chrome.exe", "크롬 열어줘", None):
            with self.assertRaises(RuntimeError):
                launch.open_browser(name)
        self.installed.assert_not_called()
        self.popen.assert_not_called()

    def test_changed_foreground(self):
        self.desktop.user.GetForegroundWindow.side_effect = [12, 12, 13]
        with self.assertRaises(RuntimeError):
            launch.open_browser("edge")

    def test_changed_owner(self):
        self.desktop.owner.side_effect = [77, None]
        with self.assertRaises(RuntimeError):
            launch.open_browser("edge")

    def test_isolation(self):
        self.assertEqual(launch.launch_isolated("edge", self.profile), 12)
        self.desktop.windows.assert_not_called()
        self.assertIn(f"--user-data-dir={self.profile}", self.popen.call_args.args[0])

    def test_personal_window_rejected(self):
        self.desktop.owner.return_value = 88
        with self.assertRaises(RuntimeError):
            launch.launch_isolated("edge", self.profile)

    def test_profile_required(self):
        self.profile.iterdir.return_value = ["existing"]
        for profile in (None, Path("relative"), self.profile):
            with self.assertRaises(RuntimeError):
                launch.launch_isolated("edge", profile)
        self.popen.assert_not_called()

    def test_launch_failure(self):
        self.popen.side_effect = PermissionError()
        with self.assertRaisesRegex(RuntimeError, "[가-힣]"):
            launch.open_browser("edge")
