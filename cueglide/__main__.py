import ctypes
import os
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk

from . import planner, windows
from .core import Pending
from .dokkaebi import blocked
from .guidance import ERROR, Guidance, guide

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
    def __init__(self, root, ask=guide):
        self.ask = ask
        self.root = root
        self.ring = Ring(root)
        self.pending = Pending()
        self.rows = []
        self.epoch = 0
        self.timer = None
        root.title("도깨비 · " + ("OpenUltron" if ask is not guide else "CueGlide"))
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
        label(header, "도깨비     ", MINT, 19)
        button(header, "Practice · 연습", self.practice)
        button(header, "새로고침", self.refresh)
        button(header, "작업·대화", self.workspace, MINT, INK)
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
        self.confirm.configure(takefocus=False)
        self.confirm.bind("<Key>", lambda _: "break")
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

    def _disarm(self):
        self.epoch += 1
        self.ring.hide()
        self.pending.clear()
        self.confirm.configure(state="disabled")
        if self.timer:
            self.root.after_cancel(self.timer)
            self.timer = None
        self.status.set("대기 중입니다. 창과 찾을 항목을 선택하세요.")

    def reset(self):
        self._disarm()
        self.list.delete(0, "end")
        self.rows = []

    def cancel(self):
        self.reset()
        self.status.set("취소했습니다. 새 위치를 확인하려면 찾기를 눌러 주세요.")

    def workspace(self):
        from .desk import Desk

        self.cancel()
        self.desk = Desk(self)
        self.root.withdraw()

    def practice(self):
        self.reset()
        epoch = self.epoch
        if not any(title == "CueGlide Practice" for _, title in windows.list_windows()):
            subprocess.Popen([sys.executable, "-m", "cueglide.practice"])
        self.root.after(
            800, lambda: self.refresh(True) if self.epoch == epoch else None
        )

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
        epoch = self.epoch
        index = self.combo.current()
        if index < 0:
            self.status.set("먼저 창을 선택하거나 연습을 눌러 보세요.")
            return
        query = self.query.get().strip()
        hwnd = self.windows[index][0]
        if ai and not query:
            self.status.set("질문을 입력하거나 찾기를 눌러 전체 목록을 보세요.")
            return
        if ai and not blocked(query):
            if not os.getenv("CUEGLIDE_MODEL") or not os.getenv("CUEGLIDE_BASE_URL"):
                self.status.set(
                    "모델 설정과 질문이 필요합니다. 모델 없이 찾기를 사용해 보세요."
                )
                return
            from tkinter.messagebox import askokcancel

            try:
                server = planner.endpoint()
                host = server.base
            except ValueError:
                host = None
            if not host:
                self.status.set(
                    "모델 서버 주소가 잘못됐습니다. 모델 없이 찾기를 사용하세요."
                )
                return
            if not askokcancel(
                "Ask AI",
                f"Send question and up to 100 control labels to {host}?\n질문과 컨트롤 이름을 이 서버에 보낼까요?",
            ):
                return
        if epoch != self.epoch or index != self.combo.current():
            return
        self.status.set("선택한 창의 항목을 확인하고 있습니다.")
        deadline = time.monotonic() + (30 if ai else 10)
        results = queue.Queue()

        def current():
            return epoch == self.epoch and time.monotonic() < deadline

        def select(question, targets):
            if not current():
                raise ValueError("취소된 요청입니다.")
            return planner.choose(question, targets, server=server)

        def work():
            if not current():
                return
            try:
                results.put(
                    self.ask(
                        query,
                        lambda: windows.snapshot(hwnd),
                        select if ai else None,
                    )
                )
            except Exception:  # noqa: BLE001 - do not expose private provider errors
                results.put(Guidance(ERROR, []))

        def receive():
            if epoch != self.epoch:
                return
            if time.monotonic() >= deadline:
                self.reset()
                self.status.set(
                    "응답 시간이 지나 안내를 중단했습니다. 대상 창을 확인하세요."
                )
                return
            if results.empty():
                self.root.after(70, receive)
                return
            answer = results.get()
            self.rows = answer.rows
            for t in self.rows:
                self.list.insert("end", f" {t.role}   {t.label}")
            self.status.set(answer.text)
            if len(self.rows) == 1 and query:
                self.list.selection_set(0)
                self.preview(False)
                self.status.set(answer.text)

        threading.Thread(target=work, daemon=True).start()
        receive()

    def preview(self, arm):
        self._disarm()
        if not self.list.curselection():
            self.status.set("찾기를 누르고 목록에서 항목 하나를 선택하세요.")
            return
        target = self.rows[self.list.curselection()[0]]
        self.ring.show(target, VIOLET if arm else MINT)
        if arm:
            self.pending.arm(self.windows[self.combo.current()][0], target)
            self.confirm.configure(state="normal")
            self.status.set(
                "선택한 창과 표시 위치를 확인하세요.\n15초 안에 1회 클릭을 누르거나 Esc로 취소하세요."
            )
        else:
            self.status.set(
                "위치만 표시합니다. 필요하면 실행 준비를 누르세요.\n확실하지 않으면 Esc로 취소하세요."
            )
        self.timer = self.root.after(15000, self.expire)

    def expire(self):
        if not self.pending.item:
            self._disarm()
            self.status.set(
                "위치 표시가 끝났습니다. 다른 항목을 선택하거나 다시 찾으세요."
            )
            return
        self.reset()
        self.status.set(
            "15초가 지나 표시와 승인을 해제했습니다. 다시 찾기를 눌러 주세요."
        )

    def act(self):
        if not self.list.curselection():
            return self.cancel()
        hwnd = self.windows[self.combo.current()][0]
        try:
            target, deadline = self.pending.consume(
                hwnd, self.rows[self.list.curselection()[0]]
            )
            self.reset()
            epoch = self.epoch
            self.root.update_idletasks()
            if epoch != self.epoch:
                return
            self.status.set(windows.click(hwnd, target, deadline=deadline))
        except (ValueError, RuntimeError) as exc:
            self.reset()
            self.status.set(f"중단했습니다. {str(exc)[:90]}")
        except Exception:  # noqa: BLE001 - do not expose private provider errors
            self.reset()
            self.status.set("입력 결과를 확인할 수 없습니다. 화면을 직접 확인하세요.")


def main(ask=guide):
    windows.enable_dpi()
    root = tk.Tk()
    App(root, ask)
    root.mainloop()


if __name__ == "__main__":
    main()
