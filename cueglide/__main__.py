import ctypes
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import ttk

from . import planner, windows
from .core import Pending, matches

INK = "#101522"
PANEL = "#1e2739"
MINT = "#63edc1"
TEXT = "#f1f5ff"
DIM = "#b3c1da"
VIOLET = "#c4afff"
FONT = "Malgun Gothic"


class Ring:
    """Non-activating transparent overlay, positioned in signed screen coordinates."""

    def __init__(self, root):
        self.root = root
        self.window = None

    def hide(self):
        if self.window:
            self.window.destroy()
            self.window = None

    def show(self, target, color):
        self.hide()
        x, y, r, b = target.rect
        width, height = r - x + 12, b - y + 12
        overlay = self.window = tk.Toplevel(self.root)
        overlay.withdraw()
        overlay.overrideredirect(True)
        key = "#010203"
        overlay.attributes("-transparentcolor", key)
        canvas = tk.Canvas(
            overlay, bg=key, highlightthickness=0, width=width, height=height
        )
        canvas.pack()
        canvas.create_rectangle(2, 2, width - 3, height - 3, outline=INK, width=5)
        canvas.create_rectangle(2, 2, width - 3, height - 3, outline=color, width=3)
        overlay.geometry(f"{width}x{height}+{x - 6}+{y - 6}")
        overlay.deiconify()
        overlay.update_idletasks()
        api = ctypes.windll.user32
        handle = api.GetParent(overlay.winfo_id())
        flags = api.GetWindowLongW(handle, -20)
        api.SetWindowLongW(handle, -20, flags | 0x080800A0)
        api.SetWindowPos(handle, -1, x - 6, y - 6, width, height, 0x0010 | 0x0040)


class App:
    def __init__(self, root):
        self.root = root
        self.ring = Ring(root)
        self.pending = Pending()
        self.rows = []
        self.epoch = 0
        self.timer = None
        root.title("CueGlide")
        root.configure(bg=INK, padx=24, pady=20)
        root.geometry("485x570")
        root.minsize(460, 540)
        root.bind("<Escape>", lambda e: self.cancel())
        self.status = tk.StringVar()
        self.query = tk.StringVar()

        def row():
            bar = tk.Frame(root, bg=INK)
            bar.pack(fill="x", pady=5)
            return bar

        def label(parent, text, color=DIM, size=10):
            tk.Label(
                parent, text=text, font=(FONT, size, "bold"), fg=color, bg=INK
            ).pack(side="left")

        def button(parent, text, command, bg=PANEL, fg=TEXT):
            widget = tk.Button(
                parent,
                text=text,
                command=command,
                font=(FONT, 10, "bold"),
                relief="flat",
                bg=bg,
                fg=fg,
                activebackground=VIOLET,
                activeforeground=INK,
                borderwidth=0,
                padx=10,
                pady=6,
                cursor="hand2",
            )
            widget.pack(side="left", padx=(0, 6))
            return widget

        header = row()
        label(header, "CueGlide     ", MINT, 19)
        button(header, "Practice · 연습", self.practice)
        button(header, "Refresh", self.refresh)
        label(row(), "01    WINDOW    /    대상 창을 선택하세요")
        self.combo = ttk.Combobox(root, state="readonly", font=(FONT, 11))
        self.combo.pack(fill="x", ipady=4)
        self.combo.bind("<<ComboboxSelected>>", lambda e: self.reset())
        label(row(), "02    CONTROL    /    버튼 이름 또는 질문")
        self.entry = tk.Entry(
            root,
            textvariable=self.query,
            bg=PANEL,
            fg=TEXT,
            insertbackground=MINT,
            font=(FONT, 12),
            relief="flat",
        )
        self.entry.pack(fill="x", ipady=7)
        self.entry.bind("<Return>", lambda e: self.find(False))
        self.query.trace_add("write", lambda *_: self.reset())
        bar = row()
        button(bar, "Find · 찾기", lambda: self.find(False), MINT, INK)
        button(bar, "Ask AI · 모델로 찾기", lambda: self.find(True))
        label(row(), "03    PREVIEW    /    항목을 선택해 위치 표시")
        self.list = tk.Listbox(
            root,
            exportselection=False,
            bg=PANEL,
            fg=TEXT,
            selectbackground=VIOLET,
            selectforeground=INK,
            relief="flat",
            font=(FONT, 11),
            height=5,
            activestyle="none",
        )
        self.list.pack(fill="both", expand=True)
        self.list.bind("<<ListboxSelect>>", lambda e: self.preview(False))
        bar = row()
        button(bar, "Act · 실행 준비", lambda: self.preview(True))
        self.confirm = button(bar, "Click once · 1회 클릭", self.act, VIOLET, INK)
        button(bar, "Esc · 취소", self.cancel)
        tk.Label(
            root,
            textvariable=self.status,
            fg=MINT,
            bg=INK,
            font=(FONT, 10),
            anchor="w",
            justify="left",
            wraplength=415,
            height=3,
        ).pack(fill="x")
        self.refresh()

    def cancel(self):
        self.epoch += 1
        self.ring.hide()
        self.pending.clear()
        self.confirm.configure(state="disabled")
        if self.timer:
            self.root.after_cancel(self.timer)
            self.timer = None
        self.status.set("Ready · 대기 중")

    def reset(self):
        self.cancel()
        self.list.delete(0, "end")
        self.rows = []

    def practice(self):
        if not any(title == "CueGlide Practice" for _, title in windows.list_windows()):
            subprocess.Popen([sys.executable, "-m", "cueglide.practice"])
        self.root.after(800, lambda: self.refresh(True))

    def refresh(self, practice=False):
        self.reset()
        self.windows = windows.list_windows()
        self.combo.set("")
        self.combo["values"] = [f"{title}   ·   {hwnd}" for hwnd, title in self.windows]
        if practice:
            for i, (_, title) in enumerate(self.windows):
                if title == "CueGlide Practice":
                    self.combo.current(i)
                    self.query.set("모양")
                    self.find(False)
                    return
        self.status.set("Choose a window or try Practice · 대상 창 선택 또는 연습")

    def find(self, ai):
        self.reset()
        index = self.combo.current()
        if index < 0:
            self.status.set("Choose a window · 먼저 창을 선택하세요")
            return
        query = self.query.get().strip()
        hwnd = self.windows[index][0]
        if ai:
            if (
                not query
                or not os.getenv("CUEGLIDE_MODEL")
                or not os.getenv("CUEGLIDE_BASE_URL")
            ):
                self.status.set(
                    "Set CUEGLIDE_BASE_URL and CUEGLIDE_MODEL, then enter a question."
                )
                return
            from tkinter.messagebox import askokcancel
            from urllib.parse import urlsplit

            host = urlsplit(os.environ["CUEGLIDE_BASE_URL"]).hostname
            if not askokcancel(
                "Ask AI",
                f"Send question and up to 100 control labels to {host}?\n질문과 컨트롤 이름을 이 서버에 보낼까요?",
            ):
                return
        self.status.set("Reading controls… · 화면 요소 확인 중")
        epoch = self.epoch
        results = queue.Queue()

        def work():
            try:
                items = windows.snapshot(hwnd)
                if ai:
                    items = [planner.choose(query, items)]
                elif query:
                    items = matches(query, items)
                results.put(items)
            except Exception as exc:
                results.put(type(exc).__name__)

        def receive():
            if epoch != self.epoch:
                return
            if results.empty():
                self.root.after(70, receive)
                return
            items = results.get()
            if isinstance(items, str):
                self.status.set(f"No target · 대상을 찾지 못했습니다 ({items})")
                return
            self.rows = items
            for t in items:
                self.list.insert("end", f" {t.role}   {t.label}")
            self.status.set(
                f"{len(items)} matches · 항목을 선택하세요"
                if items
                else "No match · 검색어를 지우고 다시 찾으세요"
            )
            if len(items) == 1:
                self.list.selection_set(0)
                self.preview(False)

        threading.Thread(target=work, daemon=True).start()
        receive()

    def preview(self, arm):
        self.cancel()
        if not self.list.curselection():
            self.status.set("Select a control · 먼저 항목을 선택하세요")
            return
        target = self.rows[self.list.curselection()[0]]
        self.ring.show(target, VIOLET if arm else MINT)
        if arm:
            self.pending.arm(self.windows[self.combo.current()][0], target)
            self.confirm.configure(state="normal")
            self.status.set(f"Click within 15s? · 15초 안에 확인하세요\n{target.label}")
        else:
            self.status.set(f"Guide · 위치만 표시합니다\n{target.label}")
        self.timer = self.root.after(15000, self.cancel)

    def act(self):
        if not self.list.curselection():
            return self.cancel()
        hwnd = self.windows[self.combo.current()][0]
        try:
            target = self.pending.take(hwnd, self.rows[self.list.curselection()[0]])
            self.reset()
            self.root.update_idletasks()
            windows.click(hwnd, target)
            self.status.set(
                "Click sent · 클릭을 보냈습니다. 화면에서 결과를 확인하세요."
            )
        except Exception as exc:
            self.reset()
            self.status.set(f"Stopped · 중단됨. 다시 찾으세요. {str(exc)[:90]}")


def main():
    windows.enable_dpi()
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
