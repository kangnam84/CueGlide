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
from .chat import Chat
from .core import Pending
from .dokkaebi import blocked
from .guidance import ERROR, Guidance, guide
from .memory import Memory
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


class App(Chat):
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
        self.query = self.text = tk.StringVar()
        self.window = root
        self.memory = Memory()
        self.route = getattr(ask, "route", lambda _, operation: operation())
        self.move_deadline = None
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

        top = tk.Frame(body, bg=body.cget("bg"))
        top.pack(fill="x", pady=(0, 12))
        caption(top, "대상 창", 14, INK, True).pack(side="left", padx=(0, 14))
        self.combo = ttk.Combobox(top, state="readonly", font=(FONT, -15))
        self.combo.pack(fill="x", ipady=2, expand=True)
        self.combo.bind("<<ComboboxSelected>>", lambda _: self.reset())

        box = tk.Frame(
            body,
            bg=WHITE,
            highlightbackground=BORDER,
            highlightthickness=1,
            padx=15,
            pady=12,
        )
        box.pack(side="bottom", fill="x", pady=(0, 0))
        search = tk.Frame(box, bg=WHITE)
        search.pack(side="bottom", fill="x", pady=(10, 0))
        button(search, "음성 입력", self.dictate).pack(side="left")
        button(search, "위치 찾기", lambda: self.find(False)).pack(side="left", padx=8)
        button(search, "모델로 찾기", lambda: self.find(True), "quiet").pack(
            side="left"
        )
        button(search, "대화 보내기", self.chat, "primary").pack(side="right")
        field = tk.Frame(
            box,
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
        self.entry.pack(fill="both", expand=True, padx=10, ipady=8)
        self.hint = caption(
            self.entry, "질문을 입력하거나 화면에서 찾을 항목을 적어 주세요", 15, MUTED
        )
        self.hint.bind("<Button-1>", lambda _: self.entry.focus_set())
        self.entry.bind("<FocusIn>", lambda _: self.hint.place_forget())
        self.entry.bind("<FocusOut>", lambda _: self.placeholder())
        self.entry.bind(
            "<Return>",
            lambda e: self.status.set("대화 보내기 또는 위치 찾기를 선택하세요."),
        )
        self.query.trace_add("write", lambda *_: self.reset())
        area = tk.Frame(
            body,
            bg=WHITE,
            highlightbackground=BORDER,
            highlightthickness=1,
            padx=19,
            pady=14,
        )
        area.pack(side="bottom", fill="x", pady=(10, 10))
        chat = tk.Frame(
            body,
            bg=WHITE,
            highlightbackground=BORDER,
            highlightthickness=1,
            padx=16,
            pady=6,
        )
        chat.pack(fill="both", expand=True)
        head = tk.Frame(chat, bg=WHITE)
        head.pack(fill="x")
        caption(head, "대화", 17, INK, True).pack(side="left")
        button(head, "대화 지우기", self.clear, "quiet").pack(side="right")
        self.log = tk.Text(
            chat,
            bg=WHITE,
            fg=INK,
            relief="flat",
            bd=0,
            height=3,
            wrap="word",
            font=(FONT, -15),
            spacing3=3,
        )
        history = ttk.Scrollbar(chat, command=self.log.yview)
        self.log.configure(yscrollcommand=history.set)
        history.pack(side="right", fill="y")
        self.log.pack(fill="both", expand=True)
        self.transcript()
        caption(area, "마우스 안내", 16, INK, True).pack(fill="x")
        actions = tk.Frame(area, bg=WHITE)
        actions.pack(side="bottom", fill="x", pady=(12, 0))
        self.move_button = button(actions, "마우스 이동", self.move)
        self.move_button.configure(takefocus=False)
        self.move_button.bind("<Key>", lambda _: "break")
        self.move_button.pack(side="left", padx=(0, 8))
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
            height=2,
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
            height=2,
            activestyle="none",
        )
        scroll = ttk.Scrollbar(results, command=self.list.yview)
        self.list.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.list.pack(fill="both", expand=True)
        self.empty = caption(
            results,
            "창을 고르고 위치 찾기를 누르면 클릭 없이 위치만 표시합니다.",
            14,
            MUTED,
        )
        self.list.bind("<<ListboxSelect>>", lambda e: self.preview(False))
        self.refresh()

    def placeholder(self):
        if self.query.get() or self.root.focus_get() == self.entry:
            self.hint.place_forget()
        else:
            self.hint.place(x=1, rely=0.5, anchor="w")

    def invalidate(self):
        self.reset()

    def move(self):
        if self.pending.item or not self.list.curselection() or not self.move_deadline:
            self.status.set("먼저 위치 찾기로 항목 하나를 선택하세요.")
            return
        target = self.rows[self.list.curselection()[0]]
        hwnd = self.windows[self.combo.current()][0]
        deadline = self.move_deadline
        self.reset()
        epoch = self.epoch
        self.root.update_idletasks()
        if epoch != self.epoch:
            return
        try:
            self.status.set(windows.move(hwnd, target, deadline=deadline))
        except (ValueError, RuntimeError) as exc:
            self.status.set(f"이동 중단 · {str(exc)[:76]}")
        except Exception:  # noqa: BLE001
            self.status.set(
                "마우스 위치를 확인하지 못했습니다. 화면을 직접 확인하세요."
            )

    def _disarm(self):
        self.move_deadline = None
        self.move_button.configure(state="disabled")
        self.epoch += 1
        self.ring.hide()
        self.pending.clear()
        self.confirm.configure(state="disabled")
        self.confirm.pack_forget()
        if self.timer:
            self.root.after_cancel(self.timer)
            self.timer = None
        self.status.set("질문은 대화 보내기, 화면 안내는 위치 찾기를 누르세요.")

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
        self.combo.set(
            "마우스로 안내할 창 선택  ·  대화만 할 때는 선택하지 않아도 됩니다"
        )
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
        if not arm:
            self.move_deadline = time.monotonic() + 15
            self.move_button.configure(state="normal")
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
