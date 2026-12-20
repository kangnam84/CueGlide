"""Direct browser requests. Only the caller can authorize a launch."""

import ctypes as c
import re
import subprocess
import time
from ctypes import wintypes as w
from pathlib import Path

_BROWSERS = {
    "chrome": "Google/Chrome/Application/chrome.exe",
    "edge": "Microsoft/Edge/Application/msedge.exe",
}


def parse(text: str) -> str | None:
    if not isinstance(text, str):
        return None
    match = re.fullmatch(
        r" *(크롬|엣지)(?:을|를)? *(?:열어|실행해) *(?:줘요?|주세요)[.!]? *", text
    )
    if match:
        return "chrome" if match[1] == "크롬" else "edge"
    return None


def _installed(name):
    # Resolve Program Files through Windows, never PATH, cwd or startup variables.
    shell = c.WinDLL("shell32")
    for folder in (0x26, 0x2A):
        base = c.create_unicode_buffer(260)
        if shell.SHGetFolderPathW(None, folder, None, 0, base) == 0:
            path = Path(base.value) / _BROWSERS[name]
            if (
                path.is_absolute()
                and path.is_file()
                and path.resolve(strict=True) == path
            ):
                return path
    raise RuntimeError(
        "표준 설치 경로에서 브라우저를 찾지 못했습니다. 설치 상태를 확인하세요."
    )


class _Desktop:
    def __init__(self):
        self.user = u = c.WinDLL("user32", use_last_error=True)
        self.kernel = k = c.WinDLL("kernel32", use_last_error=True)
        u.GetForegroundWindow.restype = w.HWND
        u.GetWindowThreadProcessId.argtypes = (w.HWND, c.POINTER(w.DWORD))
        u.GetClassNameW.argtypes = (w.HWND, w.LPWSTR, c.c_int)
        u.IsWindowVisible.argtypes = u.IsIconic.argtypes = (w.HWND,)
        u.SetForegroundWindow.argtypes = (w.HWND,)
        u.ShowWindowAsync.argtypes = (w.HWND, c.c_int)
        k.OpenProcess.restype = w.HANDLE
        k.OpenProcess.argtypes = (w.DWORD, w.BOOL, w.DWORD)
        k.QueryFullProcessImageNameW.argtypes = (
            w.HANDLE,
            w.DWORD,
            w.LPWSTR,
            c.POINTER(w.DWORD),
        )
        k.CloseHandle.argtypes = (w.HANDLE,)

    def windows(self):
        handles = []

        @c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
        def visit(hwnd, _):
            handles.append(hwnd)
            return True

        if not self.user.EnumWindows(visit, 0):
            raise RuntimeError("열린 브라우저 창을 확인하지 못했습니다.")
        return handles

    def owner(self, hwnd, path):
        if not hwnd or not self.user.IsWindowVisible(hwnd):
            return None
        kind = c.create_unicode_buffer(128)
        self.user.GetClassNameW(hwnd, kind, len(kind))
        if kind.value != "Chrome_WidgetWin_1":
            return None
        pid = w.DWORD()
        if not self.user.GetWindowThreadProcessId(hwnd, c.byref(pid)) or not pid.value:
            return None
        handle = self.kernel.OpenProcess(0x1000, False, pid.value)
        if not handle:
            return None
        try:
            image = c.create_unicode_buffer(32768)
            size = w.DWORD(len(image))
            if (
                self.kernel.QueryFullProcessImageNameW(handle, 0, image, c.byref(size))
                and Path(image.value) == path
            ):
                return pid.value
        finally:
            self.kernel.CloseHandle(handle)
        return None

    def focus(self, hwnd):
        if self.user.IsIconic(hwnd):
            self.user.ShowWindowAsync(hwnd, 9)  # SW_RESTORE
        self.user.SetForegroundWindow(hwnd)


def _wait(desktop, path, *, expected=None, child=None):
    user = desktop.user
    deadline = time.monotonic() + (3 if expected else 15)
    while time.monotonic() < deadline:
        hwnd = user.GetForegroundWindow()
        pid = desktop.owner(hwnd, path)
        if child is not None and child.poll() is not None:
            raise RuntimeError(
                "격리 브라우저가 종료되었습니다. 연습용 프로필을 확인하세요."
            )
        if (
            pid
            and (expected is None or expected == (hwnd, pid))
            and (child is None or pid == child.pid)
            and not user.IsIconic(hwnd)
            and user.GetForegroundWindow() == hwnd
            and desktop.owner(hwnd, path) == pid
            and user.GetForegroundWindow() == hwnd
        ):
            return hwnd
        time.sleep(0.1)
    raise RuntimeError(
        "브라우저가 전경에 있는지 확인하지 못했습니다. 열린 창을 직접 확인하세요."
    )


def _launch(name, profile):
    if type(name) is not str or name not in _BROWSERS:
        raise RuntimeError("크롬과 엣지만 열 수 있습니다.")
    try:
        path = _installed(name)
        desktop = _Desktop()
        args = [str(path)]
        if profile is None:
            for hwnd in desktop.windows():
                pid = desktop.owner(hwnd, path)
                if pid:
                    if desktop.owner(hwnd, path) != pid:
                        raise RuntimeError(
                            "브라우저 창이 바뀌었습니다. 다시 확인하세요."
                        )
                    desktop.focus(hwnd)
                    return _wait(desktop, path, expected=(hwnd, pid))
        else:
            profile.mkdir(parents=True, exist_ok=True)
            if profile.resolve(strict=True) != profile or any(profile.iterdir()):
                raise RuntimeError("비어 있는 새 연습용 프로필 폴더를 지정하세요.")
            args.extend(
                [
                    f"--user-data-dir={profile}",
                    "--no-first-run",
                    "--no-default-browser-check",
                    "--disable-background-networking",
                    "--disable-sync",
                    "--disable-extensions",
                    "--force-renderer-accessibility",
                    "about:blank",
                ]
            )
        proc = subprocess.Popen(args, shell=False)
        return _wait(desktop, path, child=proc if profile is not None else None)
    except (OSError, ValueError, AttributeError, c.ArgumentError) as exc:
        raise RuntimeError(
            "브라우저 실행 또는 확인에 실패했습니다. 설치 경로와 권한을 확인하세요."
        ) from exc


def open_browser(name: str) -> int:
    return _launch(name, None)


def launch_isolated(name: str, profile: Path) -> int:
    """For a trusted test harness only. Never reuse a personal browser window."""
    if (
        not isinstance(profile, Path)
        or not profile.is_absolute()
        or ".." in profile.parts
    ):
        raise RuntimeError("연습용 프로필의 절대 경로가 필요합니다.")
    return _launch(name, profile)
