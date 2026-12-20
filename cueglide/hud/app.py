"""Launch Edge with persistent preferences and observe our application window."""
import os
from pathlib import Path
import shutil
import stat
import sys
import subprocess
import threading
import time
from urllib.parse import urlsplit
import webbrowser

TITLE = '도깨비 · DOKKAEBI'


def cleanup_sessions(root, now=None):
    """Delete only old immediate session-* directories, never traverse links."""
    root = Path(root).absolute()
    if not root.exists() or root.is_symlink() or getattr(root.lstat(), 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        return
    resolved_root = root.resolve()
    cutoff = (time.time() if now is None else now) - 7 * 86400
    for child in root.glob('session-*'):
        try:
            info = child.lstat()
            if (not child.is_dir() or info.st_mtime >= cutoff
                    or child.is_symlink() or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
                    or child.resolve().parent != resolved_root):
                continue
            # A nested junction can lead outside the profile; leave such trees alone.
            unsafe = False
            for current, dirs, files in os.walk(child, followlinks=False):
                for name in dirs + files:
                    entry = Path(current) / name
                    if entry.is_symlink() or getattr(entry.lstat(), 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                        unsafe = True
                        break
                if unsafe:
                    break
            if not unsafe:
                shutil.rmtree(child)
        except OSError:
            continue  # Locked profiles may still belong to another running instance.


def matches_url(value, url):
    try:
        actual, expected = urlsplit(value), urlsplit(url)
        return (actual.scheme, actual.hostname, actual.port, actual.path or '/') == (
            expected.scheme, expected.hostname, expected.port, expected.path or '/')
    except (TypeError, ValueError):
        return False


def find_app_window(url):
    """Read UIA only: require both top-level title and a document/address URL."""
    import uiautomation as auto
    with auto.UIAutomationInitializerInThread():
        for window in auto.GetRootControl().GetChildren():
            if TITLE not in window.Name:
                continue
            pending = [(window, 0)]
            remaining = 500
            while pending and remaining:
                node, depth = pending.pop()
                remaining -= 1
                for getter in ('GetValuePattern', 'GetLegacyIAccessiblePattern'):
                    try:
                        pattern = getattr(node, getter)()
                        if pattern and matches_url(pattern.Value, url):
                            return window.NativeWindowHandle
                    except Exception:
                        pass
                if depth < 12:
                    pending.extend((child, depth + 1) for child in node.GetChildren())
    return None


def window_exists(url):
    return bool(find_app_window(url))


def window_alive(hwnd):
    import ctypes
    from ctypes import wintypes
    user = ctypes.WinDLL('user32', use_last_error=True)
    user.IsWindow.argtypes = [wintypes.HWND]
    user.IsWindow.restype = wintypes.BOOL
    user.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user.GetWindowTextW.restype = ctypes.c_int
    if not user.IsWindow(hwnd):
        return False
    title = ctypes.create_unicode_buffer(1024)
    user.GetWindowTextW(hwnd, title, len(title))
    return TITLE in title.value


def monitor(server, finder=find_app_window, is_alive=window_alive, clock=time.monotonic):
    started = clock()
    absent_since = None
    discovered = False
    hwnd = None
    while not server.stopping.wait(2):
        if clock() - started < 20:
            continue
        try:
            process=getattr(server,'window_process',None)
            if process is not None and process.poll() is not None:
                server.shutdown()
                return
            if not discovered:
                discovered = True
                manager=getattr(server,'window_manager',None)
                pids=getattr(server,'window_pids',set())
                if manager is not None and pids:
                    found=manager.find_windows(TITLE,pids)
                    hwnd=next((handle for handle in found if manager.window_pid(handle) in pids),None)
                elif finder is not find_app_window:
                    hwnd = finder(server.url)  # injected offline test finder
                if hwnd is None:
                    return  # Unknown identity is never evidence of a closed window.
            present = bool(hwnd) and is_alive(hwnd)
        except Exception:
            if hwnd is None:
                return  # Identity could not be established; do not guess closure.
            absent_since = None  # Observation failure is not proof the window closed.
            continue
        if present:
            absent_since = None
        elif absent_since is None:
            absent_since = clock()
        elif clock() - absent_since >= 5:
            server.shutdown()
            return


def launch(server):
    browser = None
    kind = 'chrome'
    if sys.platform == 'win32':
        for kind, relative in (('edge', 'Microsoft/Edge/Application/msedge.exe'),
                               ('chrome', 'Google/Chrome/Application/chrome.exe')):
            candidates = [Path(os.environ[root]) / relative for root in
                          ('PROGRAMFILES(X86)', 'PROGRAMFILES', 'LOCALAPPDATA') if os.environ.get(root)]
            browser = next((p for p in candidates if p.is_file()), None)
            if browser:
                break
    elif sys.platform == 'darwin':
        candidates = [base / 'Google Chrome.app/Contents/MacOS/Google Chrome'
                      for base in (Path('/Applications'), Path.home() / 'Applications')]
        browser = next((p for p in candidates if p.is_file()), None)
    else:
        browser = shutil.which('google-chrome') or shutil.which('chromium')
    if browser is None:
        webbrowser.open(server.url)
        return None
    base = Path.home() / 'Library/Application Support' if sys.platform == 'darwin' else Path(os.environ.get('LOCALAPPDATA', Path.home()))
    root = base / 'Dokkaebi' / kind
    if kind == 'edge':
        cleanup_sessions(root)
    profile = root / 'default'
    process = subprocess.Popen([str(browser), '--app=' + server.url,
                                '--user-data-dir=' + str(profile), '--window-size=1440,900'])
    if sys.platform == 'win32':
        from .platform.window import get_window_manager
        if getattr(server,'window_manager',None) is None:
            server.window_manager=get_window_manager()
        # The browser root owns app windows. Never adopt a reused profile's process.
        pid=getattr(process,'pid',None)
        server.window_pids={pid} if type(pid) is int and pid>0 else set()
        server.window_process=process
        threading.Thread(target=lambda: monitor(server), daemon=True).start()
        if callable(getattr(server,'settings',None)) and server.settings()['miniMode']=='mini':
            def restore_mini():
                for _ in range(20):
                    if server.stopping.wait(1) or process.poll() is not None: return
                    try:
                        server.window({'mode':'mini'})
                        return
                    except (PermissionError,ValueError,OSError): pass
            threading.Thread(target=restore_mini,daemon=True).start()
    return process
