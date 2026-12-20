"""Task desk. Model output is inert. Only this view owns its click capability."""

import queue
import threading
import time
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

from . import planner, windows
from .core import Pending
from .guidance import ERROR, Guidance
from .memory import Memory
from .tasks import parse
from .workflow import Workflow

BG, CARD, FG, MUTED, MINT, LILAC = (
    "#101522",
    "#202b40",
    "#f1f5ff",
    "#b3c1da",
    "#63edc1",
    "#c4afff",
)
FONT = "Malgun Gothic"


class Desk:
    def __init__(self, app):
        self.app = app
        self.route = getattr(app.ask, "route", lambda _, operation: operation())
        if not hasattr(app, "memory"):
            app.memory = Memory()
        self.memory = app.memory
        self.pending = Pending()
        self.epoch = 0
        self.timer = None
        self.flow = self.target = None
        self.observing = False
        self.window = win = tk.Toplevel(app.root)
        win.title("도깨비 · 작업과 대화")
        win.geometry("575x690")
        win.minsize(545, 630)
        win.configure(bg=BG, padx=18, pady=12)
        win.protocol("WM_DELETE_WINDOW", self.close)
        win.bind("<Escape>", lambda _: self.cancel())

        def row():
            bar = tk.Frame(win, bg=BG)
            bar.pack(fill="x", pady=4)
            return bar

        def button(bar, title, fn, accent=None):
            b = tk.Button(
                bar,
                text=title,
                command=fn,
                relief="flat",
                bg=accent or CARD,
                fg=BG if accent else FG,
                font=(FONT, 10, "bold"),
                padx=9,
                pady=5,
                takefocus=not accent,
                cursor="hand2",
            )
            b.pack(side="left", padx=(0, 6))
            return b

        bar = row()
        tk.Label(
            bar,
            text="도깨비   /   작업과 대화",
            bg=BG,
            fg=MINT,
            font=(FONT, 15, "bold"),
        ).pack(side="left", padx=(0, 14))
        button(bar, "한 곳 안내", self.close)
        button(bar, "새로고침", self.refresh)
        self.combo = ttk.Combobox(win, state="readonly", font=(FONT, 11))
        self.combo.pack(fill="x", ipady=4)
        self.combo.bind("<<ComboboxSelected>>", lambda _: self.cancel())
        self.text = tk.StringVar()
        self.entry = tk.Entry(
            win,
            textvariable=self.text,
            bg=CARD,
            fg=FG,
            insertbackground=MINT,
            relief="flat",
            font=(FONT, 12),
        )
        self.entry.pack(fill="x", ipady=9, pady=(12, 5))
        self.entry.bind("<Return>", lambda _: self.plan())
        self.text.trace_add("write", lambda *_: self.cancel())
        bar = row()
        button(bar, "계획 확인", self.plan, MINT)
        button(bar, "화면 재확인", self.scan)
        button(bar, "대화", self.chat)
        button(bar, "AI 계획 초안", lambda: self.chat(True))
        button(bar, "예시", lambda: self.text.set("모양 켜고 알림 켜 줘"))
        self.steps = tk.Listbox(
            win,
            bg=CARD,
            fg=FG,
            font=(FONT, 10),
            height=6,
            relief="flat",
            activestyle="none",
            selectbackground=CARD,
            selectforeground=FG,
        )
        self.steps.pack(fill="x", pady=5)
        bar = row()
        self.arm_btn = button(bar, "실행 준비", self.arm)
        self.confirm = button(bar, "이 단계 1회 클릭", self.act, LILAC)
        self.confirm.bind("<Key>", lambda _: "break")
        button(bar, "남은 단계 수정", self.revise)
        button(bar, "취소", self.cancel)
        self.status = tk.StringVar()
        tk.Label(
            win,
            textvariable=self.status,
            font=(FONT, 10, "bold"),
            bg=BG,
            fg=MINT,
            justify="left",
            anchor="w",
            wraplength=500,
            height=3,
        ).pack(fill="x")
        self.log = tk.Text(
            win,
            bg=CARD,
            fg=FG,
            font=(FONT, 10),
            height=5,
            wrap="word",
            state="disabled",
            padx=10,
            pady=6,
            relief="flat",
        )
        self.log.pack(fill="both", expand=True, pady=5)
        bar = row()
        self.names = ttk.Combobox(bar, state="readonly", width=14)
        self.names.pack(side="left", padx=(0, 6))
        button(bar, "입력 저장", self.save)
        button(bar, "불러오기", self.load)
        button(bar, "삭제", self.forget)
        button(bar, "대화 지우기", self.clear)
        self.refresh()
        idx = app.combo.current()
        if idx >= 0:
            hwnd = app.windows[idx][0]
            for i, (handle, _) in enumerate(self.windows):
                if hwnd == handle:
                    self.combo.current(i)
        self.text.set(app.query.get())
        self.status.set(
            "창을 고르고 작업을 입력하세요. 연습 창에서는 ‘예시’로 시작하세요."
        )
        self.note(
            "안내",
            "대화와 AI 초안은 실행되지 않습니다. 계획 확인 후 단계마다 직접 승인하세요.",
        )
        for line in self.memory.history():
            self.note("나" if line["role"] == "user" else "도깨비", line["content"])
        self.reload_names()

    def note(self, who, text):
        self.log.configure(state="normal")
        self.log.insert("end", f"{who}   {text}\n\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def invalidate(self):
        self.epoch += 1
        self.app.ring.hide()
        self.pending.clear()
        self.target = None
        self.arm_btn.configure(state="disabled")
        self.confirm.configure(state="disabled")
        if self.timer:
            self.window.after_cancel(self.timer)
            self.timer = None

    def cancel(self):
        self.invalidate()
        self.flow = None
        self.observing = False
        self.steps.delete(0, "end")
        self.status.set("대기 중입니다. 계획을 확인하거나 대화를 선택하세요.")

    def close(self):
        self.cancel()
        self.window.destroy()
        self.app.root.deiconify()

    def refresh(self):
        self.cancel()
        self.windows = windows.list_windows()
        self.combo.set("")
        self.combo["values"] = [f"{title} · {hwnd}" for hwnd, title in self.windows]

    def run(self, query, work, accept, timeout=12):
        token = self.epoch
        limit = time.monotonic() + timeout
        out = queue.Queue()

        def worker():
            try:
                if token == self.epoch:
                    out.put(self.route(query, work))
            except Exception:  # noqa: BLE001 - private provider errors
                out.put(Guidance(ERROR, []))

        def poll():
            if token != self.epoch:
                return
            if time.monotonic() >= limit:
                self.invalidate()
                self.status.set(
                    "시간이 지났습니다. 화면을 직접 확인하세요. 자동으로 다시 실행하지 않습니다."
                )
            elif out.empty():
                self.window.after(60, poll)
            else:
                answer = out.get()
                if answer.text == ERROR:
                    self.status.set(
                        "응답을 확인할 수 없습니다. 창 또는 모델 연결을 확인하세요."
                    )
                else:
                    accept(answer)

        threading.Thread(target=worker, daemon=True).start()
        poll()

    def plan(self):
        self.cancel()
        idx = self.combo.current()
        if idx < 0:
            self.status.set("대상 창을 선택하세요. 대화에는 창이 필요하지 않습니다.")
            return
        self.hwnd = self.windows[idx][0]
        self.pid = windows._pid(self.hwnd)
        text = self.text.get().strip()
        try:
            steps = parse(text)
        except ValueError as exc:
            self.status.set(str(exc))
            return
        self.flow = Workflow(steps)
        self.render()
        self.scan()

    def render(self):
        self.steps.delete(0, "end")
        for i, step in enumerate(self.flow.steps):
            prefix = (
                "완료"
                if i < self.flow.index
                else "현재"
                if i == self.flow.index
                else "대기"
            )
            detail = {None: "", 1: " 켜기", 0: " 끄기"}[step.state]
            if step.expect:
                detail += f" → {step.expect} 등장 확인"
            self.steps.insert("end", f"  {prefix}   {i + 1}.  {step.query}{detail}")
            self.steps.itemconfigure(i, fg=MINT if i == self.flow.index else MUTED)

    def revise(self):
        if not self.flow or self.flow.done or self.observing:
            self.status.set(
                "미확인 단계는 먼저 화면 재확인으로 확인하세요. 새 작업은 취소 후 시작하세요."
            )
            return

        def label(s):
            return (
                s.query
                + {None: "", 1: " 켜기", 0: " 끄기"}[s.state]
                + (" => " + s.expect if s.expect else "")
            )

        self.text.set(" → ".join(label(s) for s in self.flow.steps[self.flow.index :]))
        self.entry.focus_set()
        self.status.set(
            "완료한 단계를 제외했습니다. 남은 요청을 고치고 계획 확인을 누르세요."
        )

    def bound(self):
        i = self.combo.current()
        return (
            i >= 0
            and self.windows[i][0] == self.hwnd
            and self.pid
            and windows._pid(self.hwnd) == self.pid
        )

    def scan(self, attempt=0):
        self.invalidate()
        flow = self.flow
        if not flow or flow.done:
            self.status.set("새 작업을 입력하고 계획 확인을 누르세요.")
            return
        if not self.bound():
            self.cancel()
            self.status.set("대상 창이 달라졌습니다. 새로고침 후 다시 선택하세요.")
            return
        hwnd = self.hwnd
        step = flow.current
        self.status.set(
            "클릭 결과를 확인하고 있습니다."
            if self.observing
            else "현재 창에서 다음 항목을 찾고 있습니다."
        )

        def accept(answer):
            if not self.bound():
                self.cancel()
                return
            before = flow.index
            if self.observing:
                if not flow.observe(answer.rows):
                    if attempt < 3:
                        token = self.epoch
                        self.window.after(
                            350,
                            lambda: (
                                self.scan(attempt + 1) if self.epoch == token else None
                            ),
                        )
                    else:
                        self.status.set(
                            "결과 미확인 · 재클릭하지 않습니다. 화면을 확인한 뒤 화면 재확인을 누르세요."
                        )
                    return
                self.observing = False
            else:
                self.target = flow.prepare(answer.rows)
            self.render()
            self.status.set(flow.message)
            if flow.index != before:
                self.note(f"{before + 1}단계", flow.message)
                if not flow.done:
                    self.scan()
            elif self.target:
                self.app.ring.show(self.target, MINT)
                self.arm_btn.configure(state="normal")
                self.timer = self.window.after(15000, self.expire)

        self.run(
            step.query,
            lambda: Guidance(
                "화면 확인", windows.snapshot(hwnd, expected=step.expect, complete=True)
            ),
            accept,
        )

    def expire(self):
        self.invalidate()
        self.status.set("15초가 지났습니다. 화면 재확인으로 새 위치를 확인하세요.")

    def arm(self):
        if not self.target or self.observing or not self.bound():
            return
        target = self.target
        self.invalidate()
        self.target = target
        self.app.ring.show(target, LILAC)
        self.pending.arm(self.hwnd, target)
        self.confirm.configure(state="normal")
        self.timer = self.window.after(15000, self.expire)
        self.status.set(
            f"{self.flow.index + 1}단계 · {self.flow.current.query} 위치를 확인하고 15초 내 한 번만 승인하세요."
        )

    def act(self):
        if not self.pending.item or not self.target or not self.bound():
            self.invalidate()
            return
        try:
            target, deadline = self.pending.consume(self.hwnd, self.target)
            self.invalidate()
            token = self.epoch
            self.window.update_idletasks()
            if token != self.epoch or not self.bound():
                return
            origin = windows._pointer()
        except (RuntimeError, ValueError):
            self.expire()
            return
        flow = self.flow
        step = flow.current
        hwnd = self.hwnd
        self.status.set(
            "위치와 결과 조건을 다시 읽습니다. 포인터를 움직이거나 Esc로 취소할 수 있습니다."
        )

        def dispatch(answer):
            if token != self.epoch or not self.bound() or time.monotonic() >= deadline:
                self.expire()
                return
            try:
                if windows._pointer() != origin:
                    self.status.set(
                        "포인터가 움직여 중단했습니다. 화면을 재확인하세요."
                    )
                    return
                if flow.prepare(answer.rows) != target:
                    self.render()
                    self.status.set(
                        "화면이 바뀌어 클릭을 취소했습니다. 화면을 재확인하세요."
                    )
                    return
                flow.begin(target)
                self.observing = True
                result = windows.click(hwnd, target, deadline=deadline)
            except Exception:  # noqa: BLE001 - never retry input after unknown provider failures
                self.invalidate()
                self.status.set(
                    "실행이 중단됐습니다. 실제 상태를 확인하세요. 자동 재시도하지 않습니다."
                )
                return
            self.note("관측", result)
            self.scan()

        self.run(
            step.query,
            lambda: Guidance(
                "실행 전 확인",
                windows.snapshot(hwnd, expected=step.expect, complete=True),
            ),
            dispatch,
            timeout=8,
        )

    def chat(self, suggest=False):
        from .conversation import reply

        self.cancel()
        text = self.text.get().strip()
        if not text or len(text) > 1800:
            self.status.set("질문을 1~1800자 이내로 입력하세요.")
            return
        try:
            server = planner.endpoint()
        except (KeyError, ValueError):
            self.status.set(
                "모델 연결 설정이 필요합니다. 직접 입력한 작업은 모델 없이 계획 확인이 가능합니다."
            )
            return
        history = self.memory.history()[-8:]
        token = self.epoch
        if not messagebox.askokcancel(
            "대화 전송 확인",
            f"{server.base}\n모델 {server.model}\n질문과 이전 대화 {len(history)}개를 보낼까요?\n화면이나 저장된 메모는 자동 첨부하지 않습니다.",
            parent=self.window,
        ):
            return
        if token != self.epoch:
            return
        self.status.set("답변을 기다립니다. 화면 조작은 하지 않습니다.")
        failure = []

        def work():
            if token != self.epoch:
                return Guidance(ERROR, [])
            try:
                return Guidance(reply(server, history, text, suggest=suggest), [])
            except ValueError as exc:
                failure.append(True)
                return Guidance(str(exc), [])

        def accept(answer):
            if failure:
                self.status.set(answer.text)
                return
            self.memory.add("user", text)
            self.memory.add("assistant", answer.text)
            self.note("나", text)
            self.note("초안" if suggest else "도깨비", answer.text)
            self.text.set(answer.text.replace("\n", " → ") if suggest else "")
            self.status.set(
                "실행하지 않았습니다. 초안을 검토한 후 계획 확인을 누르세요."
                if suggest
                else "대화만 진행했습니다. 다음 질문을 입력하세요."
            )

        self.run(text, work, accept, timeout=32)

    def clear(self):
        self.cancel()
        self.memory.clear_chat()
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")
        self.status.set("이 창의 대화를 지웠습니다. 따로 저장한 메모는 유지됩니다.")

    def reload_names(self):
        try:
            self.names["values"] = self.memory.names()
            self.names.set("")
        except ValueError as exc:
            self.status.set(str(exc))

    def save(self):
        self.cancel()
        value = self.text.get()
        name = simpledialog.askstring(
            "이 PC에 저장",
            "현재 입력을 저장할 이름을 적으세요. 비밀정보는 제외하세요.",
            parent=self.window,
        )
        if not name:
            return
        try:
            if self.memory.recall(name) is not None and not messagebox.askyesno(
                "메모 변경", "같은 이름의 메모를 덮어쓸까요?", parent=self.window
            ):
                return
            self.memory.remember(name, value)
            self.reload_names()
            self.names.set(name.strip())
            self.status.set("현재 Windows 계정으로 암호화해 저장했습니다.")
        except ValueError as exc:
            self.status.set(str(exc))

    def load(self):
        self.cancel()
        try:
            value = self.memory.recall(self.names.get())
            if value is None:
                self.status.set("불러올 메모 이름을 선택하세요.")
                return
            self.text.set(value)
            self.status.set("입력란에만 불러왔습니다. 내용을 확인하세요.")
        except ValueError as exc:
            self.status.set(str(exc))

    def forget(self):
        self.cancel()
        name = self.names.get()
        if name and messagebox.askyesno(
            "저장한 메모 삭제", "선택한 메모를 삭제할까요?", parent=self.window
        ):
            try:
                self.memory.forget(name)
                self.reload_names()
                self.status.set("저장한 메모를 삭제했습니다.")
            except ValueError as exc:
                self.status.set(str(exc))
