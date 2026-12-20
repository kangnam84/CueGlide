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
from .surface import brief

INK = "#101522"
MINT = "#63edc1"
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
        from .surface import BLUE, BORDER, INK, MUTED, WHITE, button, caption, shell

        root.bind("<Escape>", lambda e: self.cancel())
        self.status = tk.StringVar()
        self.query = tk.StringVar()
        body, rail = shell(root, "화면 안내", self.workspace, self.refresh)
        caption(rail, "처음 사용하시나요?", 14, WHITE, True).pack(fill="x")
        caption(
            rail, "연습 창에서 안전하게\n위치 표시를 체험하세요.", 13, "#C6D9F5"
        ).pack(fill="x", pady=(7, 14))
        button(rail, "연습 시작", self.practice).pack(fill="x")
        caption(
            rail,
            "OpenUltron 연결" if ask is not guide else "독립 실행",
            13,
            "#A2CFFF",
            True,
        ).pack(side="bottom", fill="x")

        def card():
            box = tk.Frame(
                body,
                bg=WHITE,
                highlightbackground=BORDER,
                highlightthickness=1,
                padx=19,
                pady=15,
            )
            box.pack(fill="x", pady=(0, 14))
            return box

        box = card()
        caption(box, "무엇을 찾고 계신가요?", 20, INK, True).pack(fill="x")
        caption(
            box,
            "창을 선택하고 찾을 항목을 입력하세요. 위치만 표시하며 자동으로 클릭하지 않습니다.",
            14,
            MUTED,
        ).pack(fill="x", pady=(4, 15))
        self.combo = ttk.Combobox(box, state="readonly", font=(FONT, -15))
        self.combo.pack(fill="x", ipady=3)
        self.combo.bind("<<ComboboxSelected>>", lambda e: self.reset())
        search = tk.Frame(box, bg=WHITE)
        search.pack(fill="x", pady=(12, 0))
        button(search, "모델로 찾기", lambda: self.find(True)).pack(side="right")
        button(search, "찾기", lambda: self.find(False), "primary").pack(
            side="right", padx=9
        )
        field = tk.Frame(
            search,
            bg=WHITE,
            highlightthickness=1,
            highlightbackground=BORDER,
            highlightcolor=BLUE,
        )
        field.pack(fill="both", expand=True)
        self.entry = tk.Entry(
            field,
            textvariable=self.query,
            bg=WHITE,
            fg=INK,
            insertbackground=BLUE,
            font=(FONT, -16),
            relief="flat",
        )
        self.entry.pack(fill="both", expand=True, padx=10)
        self.hint = caption(self.entry, "예를 들어 “저장 버튼 어디 있어?”", 15, MUTED)
        self.hint.bind("<Button-1>", lambda _: self.entry.focus_set())
        self.entry.bind("<FocusIn>", lambda _: self.hint.place_forget())
        self.entry.bind("<FocusOut>", lambda _: self.placeholder())
        self.entry.bind("<Return>", lambda e: self.find(False))
        self.query.trace_add("write", lambda *_: self.reset())
        area = tk.Frame(
            body,
            bg=WHITE,
            highlightbackground=BORDER,
            highlightthickness=1,
            padx=19,
            pady=14,
        )
        area.pack(fill="both", expand=True)
        caption(area, "찾은 항목", 16, INK, True).pack(fill="x")
        actions = tk.Frame(area, bg=WHITE)
        actions.pack(side="bottom", fill="x", pady=(12, 0))
        self.prepare = button(actions, "실행 준비", lambda: self.preview(True))
        self.prepare.pack(side="left")
        button(actions, "취소  Esc", self.cancel, "quiet").pack(side="left", padx=6)
        self.confirm = button(actions, "1회 클릭", self.act, "danger")
        self.confirm.configure(takefocus=False)
        self.confirm.bind("<Key>", lambda _: "break")
        tk.Label(
            area,
            textvariable=self.status,
            fg="#164997",
            bg="#EDF5FF",
            font=(FONT, -14),
            anchor="w",
            justify="left",
            wraplength=610,
            height=3,
            padx=14,
        ).pack(side="bottom", fill="x")
        results = tk.Frame(area, bg=WHITE)
        results.pack(fill="both", expand=True, pady=10)
        self.list = tk.Listbox(
            results,
            exportselection=False,
            bg=WHITE,
            fg=INK,
            selectbackground="#DFEDFF",
            selectforeground="#103DA0",
            relief="flat",
            bd=0,
            highlightthickness=0,
            font=(FONT, -16),
            height=3,
            activestyle="none",
        )
        scroll = ttk.Scrollbar(results, command=self.list.yview)
        self.list.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.list.pack(fill="both", expand=True)
        self.empty = caption(
            results, "검색 결과에서 항목을 선택하면 위치를 표시합니다.", 14, MUTED
        )
        self.list.bind("<<ListboxSelect>>", lambda e: self.preview(False))
        self.refresh()

    def placeholder(self):
        if self.query.get() or self.root.focus_get() == self.entry:
            self.hint.place_forget()
        else:
            self.hint.place(x=1, rely=0.5, anchor="w")

    def _disarm(self):
        self.epoch += 1
        self.ring.hide()
        self.pending.clear()
        self.confirm.configure(state="disabled")
        self.confirm.pack_forget()
        if self.timer:
            self.root.after_cancel(self.timer)
            self.timer = None
        self.status.set(
            "찾기를 누르세요. 입력란을 비우면 창의 전체 항목을 볼 수 있습니다."
        )

    def reset(self):
        self._disarm()
        self.placeholder()
        self.empty.place(relx=0.5, rely=0.5, anchor="center")
        self.prepare.configure(state="disabled")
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
        self.combo.set("안내할 창 선택")
        self.combo["values"] = [f"{title}   ·   {hwnd}" for hwnd, title in self.windows]
        if practice:
            for i, (_, title) in enumerate(self.windows):
                if title == "CueGlide Practice":
                    self.combo.current(i)
                    self.query.set("모양")
                    self.find(False)
                    return
        self.status.set("처음이라면 왼쪽의 연습 시작을 눌러 보세요.")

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
                "모델로 찾기",
                f"{host}에 질문과 최대 100개 항목 이름을 보낼까요?",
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
            if self.rows:
                self.empty.place_forget()
            roles = {
                "Button": "버튼",
                "CheckBox": "체크 상자",
                "RadioButton": "옵션",
                "Hyperlink": "링크",
                "TabItem": "탭",
                "MenuItem": "메뉴",
                "ListItem": "목록",
                "TreeItem": "트리",
            }
            for t in self.rows:
                self.list.insert("end", f"  {roles.get(t.role, '항목')}     {t.label}")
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
        self.prepare.configure(state="disabled" if arm else "normal")
        if arm:
            self.confirm.pack(side="right")
            self.pending.arm(self.windows[self.combo.current()][0], target)
            self.confirm.configure(state="normal")
            self.status.set(
                f"창  {brief(self.windows[self.combo.current()][1], 16)}    ›    항목  {brief(target.label, 17)}\n15초 안에 1회 클릭을 누르거나 Esc로 취소하세요."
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
