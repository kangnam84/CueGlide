"""Shared chat transcript and cancellable model requests."""

import os
import queue
import threading
import time
from tkinter import messagebox

from . import launch, planner, voice
from .guidance import ERROR, Guidance


class Chat:
    def bind_chat(self, parent):
        from urllib.parse import urlsplit

        from .surface import button

        self.waiting = False
        self.recording = None
        self.launch_ticket = None
        self.approve = button(parent, "열기 승인", self.launch_once, "primary")
        self.approve.configure(takefocus=False)
        self.approve.bind("<Key>", lambda _: "break")
        self.stop = button(parent, "중지", self.cancel)
        try:
            self.endpoint = (
                self.app.endpoint if hasattr(self, "app") else planner.endpoint()
            )
            if self.endpoint:
                return f"Enter 전송   ·   Shift+Enter 줄바꿈   ·   {urlsplit(self.endpoint.base).netloc}  /  최근 대화 8개 포함"
        except (KeyError, ValueError):
            self.endpoint = None
        return "대화 서버 미설정   ·   화면 안내와 브라우저 열기는 사용 가능"

    def stop_chat(self):
        if getattr(self, "recording", None):
            self.recording.set()
            self.recording = None
        self.waiting = False
        self.launch_ticket = None
        if hasattr(self, "approve"):
            self.approve.pack_forget()
            self.stop.pack_forget()

    def launch_once(self):
        ticket = self.launch_ticket
        if not ticket:
            return
        name, epoch, deadline = ticket
        self.launch_ticket = None
        self.approve.pack_forget()
        if epoch != self.epoch or time.monotonic() >= deadline:
            self.status.set("승인 시간이 지났습니다. 다시 요청하세요.")
            return
        label = "크롬" if name == "chrome" else "엣지"
        try:
            hwnd = launch.open_browser(name)
            result = f"{label} 창이 화면 앞에 표시된 것을 확인했습니다."
            self.refresh()
            for i, (handle, _) in enumerate(self.windows):
                if hwnd == handle:
                    self.combo.current(i)
                    break
        except RuntimeError as exc:
            result = str(exc)
        self.memory.add("assistant", result)
        self.note("도깨비", result)
        self.status.set(result)

    def propose_browser(self, name, text):
        label = "크롬" if name == "chrome" else "엣지"
        self.text.set("")
        self.memory.add("user", text)
        self.note("나", text)
        self.note(
            "도깨비",
            f"{label} 창을 앞으로 가져오거나 새로 엽니다. 아래에서 15초 안에 승인하세요.",
        )
        self.status.set("승인 대기 중입니다. Esc로 취소할 수 있습니다.")
        self.launch_ticket = (name, self.epoch, time.monotonic() + 15)
        token = self.epoch
        self.approve.configure(text=f"{label} 열기 승인")
        self.approve.pack(side="right", padx=5)

        def expire():
            if self.epoch == token and self.launch_ticket:
                self.cancel()
                self.status.set("승인 시간이 지났습니다. 다시 요청하세요.")

        self.window.after(15000, expire)

    def listen(self):
        from .local_voice import transcribe

        cancel = self.recording = threading.Event()
        self.stop.pack(side="right")
        device = os.getenv("DOKKAEBI_VOICE_LABEL", "기본 녹음 장치")
        self.status.set(f"{device}에서 6초간 듣고 있습니다. Esc로 취소할 수 있습니다.")
        out = queue.Queue()

        def capture():
            try:
                out.put((True, transcribe(cancel)))
            except RuntimeError as exc:
                out.put((False, str(exc)))

        def receive():
            if cancel.is_set() or self.recording is not cancel:
                return
            if out.empty():
                self.window.after(80, receive)
                return
            ok, result = out.get()
            self.stop_chat()
            if ok:
                self.text.set((self.text.get() + " " + result).strip())
                self.entry.focus_set()
                self.status.set("받아썼습니다. 내용을 확인한 뒤 Enter로 보내세요.")
            else:
                self.status.set(result)

        threading.Thread(target=capture, daemon=True).start()
        receive()

    def dictate(self):
        self.cancel()
        if os.getenv("DOKKAEBI_VOICE_MODEL"):
            self.listen()
            return
        token = self.epoch
        if (
            not messagebox.askokcancel(
                "Windows 음성 입력",
                "Windows 음성 입력(Win+H)을 열까요? 음성은 Microsoft 온라인 음성 인식으로 전송될 수 있습니다.\n받아쓰기를 끝낸 뒤 내용을 확인하고 직접 전송하세요.",
                parent=self.window,
                default="cancel",
            )
            or token != self.epoch
        ):
            return
        self.entry.focus_set()

        def launch():
            if token != self.epoch:
                return
            try:
                voice.start(self.entry)
                self.status.set(
                    "Windows 음성 입력을 요청했습니다. 받아쓰기를 마치고 내용을 확인하세요."
                )
            except RuntimeError as exc:
                self.status.set(f"{exc} 입력란에서 직접 Win+H를 눌러도 됩니다.")

        self.window.after(200, launch)

    def transcript(self):
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.tag_configure(
            "speaker", foreground="#165BD8", font=("Malgun Gothic", -14, "bold")
        )
        self.log.configure(state="disabled")
        if hasattr(self, "welcome"):
            self.update_sessions()
        elif not self.memory.history():
            self.note(
                "도깨비",
                "무엇을 도와드릴까요? 질문을 입력하거나 음성 입력을 눌러 보세요.",
            )
        for line in self.memory.history():
            self.note("나" if line["role"] == "user" else "도깨비", line["content"])

    def note(self, who, text):
        self.log.configure(state="normal")
        if hasattr(self, "welcome"):
            self.welcome.place_forget()
            self.update_sessions()
        self.log.insert("end", who + "\n", "speaker")
        self.log.insert("end", text + "\n\n")
        self.log.see("end")
        self.log.configure(state="disabled")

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
                if self.waiting:
                    self.stop_chat()
                if answer.text == ERROR:
                    self.status.set(
                        "응답을 확인할 수 없습니다. 창 또는 모델 연결을 확인하세요."
                    )
                else:
                    accept(answer)

        threading.Thread(target=worker, daemon=True).start()
        poll()

    def chat(self, suggest=False):
        from .conversation import reply

        if self.waiting or self.recording:
            return
        text = self.text.get().strip()
        if not text or len(text) > 1800:
            self.status.set("질문을 1~1800자 이내로 입력하세요.")
            return
        self.cancel()
        name = launch.parse(text)
        if name and not suggest:
            self.propose_browser(name, text)
            return
        try:
            server = planner.endpoint()
        except (KeyError, ValueError):
            self.status.set(
                "대화 서버가 설정되지 않았습니다. 화면 안내는 계속 사용할 수 있습니다."
            )
            return
        if server != self.endpoint:
            self.status.set(
                "대화 서버가 바뀌어 전송하지 않았습니다. 설정을 확인한 뒤 다시 실행하세요."
            )
            return
        history = self.memory.history()[-8:]
        if not suggest:
            self.text.set("")
        token = self.epoch
        self.memory.add("user", text)
        self.note("나", text)
        self.waiting = True
        self.stop.pack(side="right")
        self.status.set("답변을 기다리고 있습니다. Esc로 중지할 수 있습니다.")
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
                if not self.text.get():
                    self.text.set(text)
                    self.status.set(answer.text)
                return
            self.memory.add("assistant", answer.text)
            self.note("초안" if suggest else "도깨비", answer.text)
            if suggest and self.text.get().strip() == text:
                self.text.set(answer.text.replace("\n", " → "))
            self.status.set(
                "실행하지 않았습니다. 초안을 검토한 후 계획 확인을 누르세요."
                if suggest
                else "대화만 진행했습니다. 다음 질문을 입력하세요."
            )

        self.run(text, work, accept, timeout=32)

    def clear(self):
        if not messagebox.askyesno(
            "대화 지우기",
            "진행 중인 요청과 클릭 승인이 취소됩니다. 대화 기록을 지울까요? 저장한 입력은 유지됩니다.",
            parent=self.window,
            default="no",
        ):
            return
        self.cancel()
        self.memory.clear_chat()
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")
        self.transcript()
        self.status.set("이 창의 대화를 지웠습니다. 따로 저장한 메모는 유지됩니다.")
